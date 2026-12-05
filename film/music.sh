#!/usr/bin/env bash
# Lays a music track under the rendered film and clips.
#   film/music.sh [track] [video.mp4 …]
# The silent renders are read from "Claude outputs/launch-film/silent/" (a render found beside
# them without sound is moved there first) and written with the music beside that folder.
# A track shorter than a video is repeated with a crossfade; the video then ends on the track's
# own ending. Needs ffmpeg.
set -euo pipefail
cd "$(dirname "$0")/../Claude outputs/launch-film"
track=${1:-music/bed-68s.mp3}
shift || true
[ $# -gt 0 ] || set -- ecst-launch-film.mp4 clip-visitor-applicant.mp4 clip-student.mp4 clip-teacher.mp4 clip-administration.mp4
LEVEL=-4dB   # the track sits near -14 LUFS; under a film with no voice -18 is enough
OVERLAP=5    # seconds of crossfade between two rounds of the track
length() { ffprobe -v error -show_entries format=duration -of csv=p=0 "$1"; }
has_sound() { [ -n "$(ffprobe -v error -select_streams a -show_entries stream=index -of csv=p=0 "$1")" ]; }

mkdir -p silent
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
for video in "$@"; do
  if [ -f "$video" ] && ! has_sound "$video"; then mv "$video" "silent/$video"; fi
  [ -f "silent/$video" ] || { echo "no silent render of $video" >&2; continue; }
  seconds=$(length "silent/$video")
  one=$(length "$track")
  # Enough rounds of the track to cover the video.
  rounds=$(python3 -c "import math; print(max(1, math.ceil(($seconds - $OVERLAP) / ($one - $OVERLAP))))")
  bed="$work/bed.wav"
  if [ "$rounds" -eq 1 ]; then
    ffmpeg -v error -y -i "$track" -c:a pcm_s16le "$bed"
  else
    inputs=() chain="[0:a]"
    for ((i = 0; i < rounds; i++)); do inputs+=(-i "$track"); done
    filter=""
    for ((i = 1; i < rounds; i++)); do
      filter+="${chain}[$i:a]acrossfade=d=$OVERLAP:c1=qsin:c2=qsin[a$i];"
      chain="[a$i]"
    done
    ffmpeg -v error -y "${inputs[@]}" -filter_complex "${filter%;}" -map "$chain" -c:a pcm_s16le "$bed"
  fi
  # Start late enough for the track's ending to fall on the video's.
  start=$(python3 -c "print(max(0, $(length "$bed") - $seconds))")
  fade=$(python3 -c "print($seconds - 2.5)")
  ffmpeg -v error -y -i "silent/$video" -ss "$start" -i "$bed" \
    -filter_complex "[1:a]afade=t=in:d=1.2,volume=$LEVEL,afade=t=out:st=$fade:d=2.5,apad[a]" \
    -map 0:v -map "[a]" -c:v copy -c:a aac -b:a 192k -ar 48000 -t "$seconds" -movflags +faststart "$video"
  echo "$video: ${seconds}s, $rounds round(s) of the track"
done
