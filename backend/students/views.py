import django_filters
from django.utils.translation import gettext
from drf_spectacular.utils import OpenApiParameter, extend_schema
from rest_framework import generics, mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.parsers import JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from accounts import rbac
from audit.services import RequestMeta
from core.errors import Conflict
from core.idempotency import run_once
from core.permissions import capability
from results.services import cumulative_gpas

from . import importer, promotion, services, tracks
from .models import StudentImportBatch, StudentRecord
from .serializers import (
    ImportBatchSerializer,
    ImportRowSerializer,
    ImportUploadSerializer,
    MyTrackSerializer,
    PromotionPreviewSerializer,
    PromotionRequestSerializer,
    PromotionResultSerializer,
    StudentFinishSerializer,
    StudentRecordSerializer,
    StudentRecordWriteSerializer,
    TrackChoiceSerializer,
    TrackDecisionResultSerializer,
    TrackDecisionSerializer,
)


class StudentRecordFilter(django_filters.FilterSet):
    """The record's own fields, and whether the student has made their account yet (owner,
    2026-12-16: who activated and who did not, to follow up those who did not)."""

    has_account = django_filters.BooleanFilter(
        field_name="user", lookup_expr="isnull", exclude=True, label="Has made their account"
    )

    class Meta:
        model = StudentRecord
        fields = ["program", "department", "level", "semester", "track", "status", "has_account"]


class StudentRecordViewSet(
    mixins.CreateModelMixin,
    mixins.UpdateModelMixin,
    mixins.DestroyModelMixin,
    viewsets.ReadOnlyModelViewSet,
):
    """Official student records, filtered to the caller's departments.

    Department managers and supervisors add and correct their department's records;
    managers also delete a record added by mistake (owner 2026-09-29).
    """

    serializer_class = StudentRecordSerializer
    permission_classes = [
        IsAuthenticated,
        capability("students.view", "students.manage", "students.delete"),
    ]
    lookup_field = "public_id"
    filterset_class = StudentRecordFilter
    search_fields = ["university_number", "full_name_ar", "full_name_en", "email"]
    ordering_fields = ["university_number", "level", "semester", "full_name_ar"]
    http_method_names = ["get", "post", "patch", "delete", "head", "options"]

    def get_queryset(self):
        queryset = StudentRecord.objects.select_related("program", "department", "track")
        return rbac.scope_for(self.request.user, "students.view").filter(
            queryset, "department", "program"
        )

    def get_serializer_class(self):
        if self.request.method in ("POST", "PATCH"):
            return StudentRecordWriteSerializer
        return StudentRecordSerializer

    @extend_schema(request=StudentRecordWriteSerializer, responses={201: StudentRecordSerializer})
    def create(self, request, *args, **kwargs):
        data = self.get_serializer(data=request.data)
        data.is_valid(raise_exception=True)
        obj = services.create_record(RequestMeta.from_request(request), **data.validated_data)
        return Response(StudentRecordSerializer(obj).data, status=status.HTTP_201_CREATED)

    @extend_schema(request=StudentRecordWriteSerializer, responses=StudentRecordSerializer)
    def partial_update(self, request, *args, **kwargs):
        obj = self.get_object()
        data = self.get_serializer(obj, data=request.data, partial=True)
        data.is_valid(raise_exception=True)
        obj = services.update_record(RequestMeta.from_request(request), obj, **data.validated_data)
        return Response(StudentRecordSerializer(obj).data)

    def perform_destroy(self, instance):
        services.delete_record(RequestMeta.from_request(self.request), instance)

    def get_permissions(self):
        if self.action == "finish":
            return [IsAuthenticated(), capability("students.view", "students.finish")()]
        return super().get_permissions()

    @extend_schema(request=StudentFinishSerializer, responses=StudentRecordSerializer)
    @action(detail=True, methods=["post"])
    def finish(self, request, public_id=None):
        """Graduated or withdrawn, with a reason; ``active`` undoes one recorded by mistake."""
        data = StudentFinishSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        student = services.set_finished(
            RequestMeta.from_request(request), self.get_object(), **data.validated_data
        )
        return Response(StudentRecordSerializer(student).data)


class StudentImportViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet
):
    """Validate → preview → commit the college's student file (Excel or CSV)."""

    serializer_class = ImportBatchSerializer
    permission_classes = [IsAuthenticated, capability("students.import")]
    lookup_field = "public_id"
    queryset = StudentImportBatch.objects.select_related("uploaded_by")
    # Parsers are chosen before the action is known, so declare both here.
    parser_classes = [MultiPartParser, JSONParser]

    @extend_schema(
        request={"multipart/form-data": ImportUploadSerializer},
        responses={201: ImportBatchSerializer},
    )
    def create(self, request):
        upload = ImportUploadSerializer(data=request.data)
        upload.is_valid(raise_exception=True)
        file = upload.validated_data["file"]
        try:
            batch = importer.validate_file(RequestMeta.from_request(request), file.name, file)
        except importer.ImportFileError as error:
            raise ValidationError({"file": [str(error)]}) from None
        except UnicodeDecodeError:
            raise ValidationError({"file": [gettext("Save the CSV as UTF-8.")]}) from None
        return Response(ImportBatchSerializer(batch).data, status=status.HTTP_201_CREATED)

    @extend_schema(responses=ImportRowSerializer(many=True))
    @action(detail=True, methods=["get"])
    def rows(self, request, public_id=None):
        batch = self.get_object()
        rows = batch.rows.all()
        wanted = request.query_params.get("action")
        if wanted:
            rows = rows.filter(action=wanted)
        page = self.paginate_queryset(rows)
        return self.get_paginated_response(ImportRowSerializer(page, many=True).data)

    @extend_schema(request=None, responses={200: ImportBatchSerializer})
    @action(detail=True, methods=["post"])
    def commit(self, request, public_id=None):
        def perform():
            try:
                batch = importer.commit(RequestMeta.from_request(request), self.get_object())
            except importer.BatchClosed as error:
                raise Conflict(str(error), code="batch_closed") from None
            return Response(ImportBatchSerializer(batch).data)

        return run_once(request, perform)

    @extend_schema(request=None, responses={200: ImportBatchSerializer})
    @action(detail=True, methods=["post"])
    def reject(self, request, public_id=None):
        try:
            batch = importer.reject(RequestMeta.from_request(request), self.get_object())
        except importer.BatchClosed as error:
            raise Conflict(str(error), code="batch_closed") from None
        return Response(ImportBatchSerializer(batch).data)


class StudentPromotionView(APIView):
    """«ترفيع الطلاب»: preview, then move the active students on a semester (owner, 2026-11-05).

    GET ``?department=`` lists who goes where; POST applies it once per term, leaving out
    ``exclude`` (public ids) — those who stay.
    """

    permission_classes = [IsAuthenticated, capability("students.promote")]

    @extend_schema(
        operation_id="student_promotion_preview",
        parameters=[OpenApiParameter("department", int, required=False)],
        responses=PromotionPreviewSerializer,
    )
    def get(self, request):
        department = request.query_params.get("department")
        try:
            department_id = int(department) if department else None
        except ValueError:
            raise ValidationError({"department": [gettext("Invalid department.")]}) from None
        return Response(
            PromotionPreviewSerializer(promotion.preview(request.user, department_id)).data
        )

    @extend_schema(
        operation_id="student_promotion_apply",
        request=PromotionRequestSerializer,
        responses=PromotionResultSerializer,
    )
    def post(self, request):
        data = PromotionRequestSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        done = promotion.promote(
            RequestMeta.from_request(request),
            department_id=data.validated_data.get("department"),
            exclude=data.validated_data["exclude"],
        )
        return Response(PromotionResultSerializer(done).data)


@extend_schema(tags=["me"])
class MyTrackView(APIView):
    """The track a student asks for, until it is decided (owner, 2026-12-23)."""

    permission_classes = [IsAuthenticated]

    @extend_schema(request=MyTrackSerializer, responses={204: None})
    def put(self, request):
        data = MyTrackSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        record_ = StudentRecord.objects.filter(user=request.user).first()
        tracks.wish(RequestMeta.from_request(request), record_, data.validated_data["track"])
        return Response(status=status.HTTP_204_NO_CONTENT)


@extend_schema(tags=["students"])
class TrackChoicesView(generics.GenericAPIView):
    """Who waits for a track, and deciding it for one student or many (owner, 2026-12-23)."""

    serializer_class = TrackChoiceSerializer
    permission_classes = [IsAuthenticated, capability("students.manage")]

    def get_queryset(self):
        return StudentRecord.objects.none()  # for the schema; the list is tracks.listed

    @extend_schema(
        operation_id="track_choices_list",
        parameters=[
            OpenApiParameter("program", int, required=False),
            OpenApiParameter("state", str, required=False, enum=["waiting", "chosen"]),
            OpenApiParameter("search", str, required=False),
        ],
        responses=TrackChoiceSerializer(many=True),
    )
    def get(self, request):
        query = request.query_params
        program = query.get("program", "")
        rows = tracks.listed(
            request.user,
            program=int(program) if program.isdecimal() else None,
            state="chosen" if query.get("state") == "chosen" else "waiting",
            search=query.get("search", "").strip(),
        )
        page = self.paginate_queryset(rows)
        # Everyone who manages a student reads their results (rbac), and only then the average.
        seen = [s for s in page if rbac.can_for(request.user, "results.view", s)]
        context = {**self.get_serializer_context(), "gpas": cumulative_gpas(seen)}
        return self.get_paginated_response(
            TrackChoiceSerializer(page, many=True, context=context).data
        )

    @extend_schema(request=TrackDecisionSerializer, responses=TrackDecisionResultSerializer)
    def post(self, request):
        data = TrackDecisionSerializer(data=request.data)
        data.is_valid(raise_exception=True)
        changed = tracks.decide(
            RequestMeta.from_request(request),
            data.validated_data["students"],
            data.validated_data["track"],
        )
        return Response({"changed": changed})
