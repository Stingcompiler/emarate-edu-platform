import type { Schemas } from "@ecst/api";
import { useQuery } from "@tanstack/react-query";
import { useEffect, useState } from "react";

import { ALL } from "../components/Pager";
import { api, everyPage } from "./api";

export type Session = Schemas["LiveSession"];
export type Provider = Session["provider"];

export const PROVIDER: Record<Provider, string> = {
  teams: "Teams",
  meet: "Meet",
  zoom: "Zoom",
  other: "رابط",
};

const MINUTE = 60_000;

/**
 * The live sessions the person may see, or one course's. Asked again every minute: the meeting's
 * link comes with the session once it opens, a quarter of an hour before the start. ``now``
 * moves with it.
 */
export function useLiveSessions(offering?: number) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const timer = setInterval(() => setNow(Date.now()), MINUTE / 2);
    return () => clearInterval(timer);
  }, []);
  const sessions = useQuery({
    queryKey: offering ? ["live", offering] : ["live"],
    refetchInterval: MINUTE,
    queryFn: async () =>
      everyPage((page) =>
        api.GET("/api/v1/live-sessions", { params: { query: { ...ALL, page, offering } } }),
      ),
  });
  return { ...sessions, now };
}

export const isLive = (s: Session, now: number): boolean =>
  s.status !== "cancelled" && Date.parse(s.starts_at) <= now && Date.parse(s.ends_at) > now;

/** The meeting to open now: about to start or running, and theirs to open. */
export const meetingNow = (s: Session, now: number): string | undefined =>
  (Date.parse(s.opens_at) <= now && Date.parse(s.ends_at) > now && s.open_url) || undefined;

/** «انضمام عبر Zoom»: where the link leads. */
export const joinLabel = (s: Session): string =>
  s.provider === "other" ? "انضمام" : `انضمام عبر ${PROVIDER[s.provider]}`;

const HOSTS: [RegExp, Provider][] = [
  [/(^|\.)zoom\.(us|com)$/, "zoom"],
  [/^meet\.google\.com$/, "meet"],
  [/(^|\.)teams\.(microsoft\.com|live\.com|cloud\.microsoft)$/, "teams"],
];
const KNOWN =
  /(?:^|\s)((?:[\w-]+\.)*(?:zoom\.us|meet\.google\.com|teams\.microsoft\.com|teams\.live\.com)\/[^\s<>"]*)/i;
const NO_MEETING = ["", "/", "/new", "/landing", "/home", "/join", "/v2", "/v2/"];

const parse = (text: string): URL | null => {
  try {
    return new URL(text);
  } catch {
    return null;
  }
};
const providerOf = (url: URL) => HOSTS.find(([host]) => host.test(url.hostname))?.[1];

/**
 * The meeting's link in what the teacher pasted: often the whole invitation, or the address
 * without its https://. ``problem`` says why it would not open a meeting (the server refuses it
 * too: ``live.services.check_link``).
 */
export function readMeeting(text: string): { url?: string; provider?: Provider; problem?: string } {
  const found = (text.match(/https?:\/\/[^\s<>"]+/gi) ?? [])
    .map((u) => u.replace(/[.,;)\]،؛]+$/, ""))
    .map(parse)
    .filter((u) => u !== null);
  const bare = found.length ? null : KNOWN.exec(text)?.[1];
  const url = found.find(providerOf) ?? found[0] ?? (bare ? parse(`https://${bare}`) : null);
  if (!url) return { problem: "الصق رابط الاجتماع كاملًا، ويبدأ بـ https://" };
  const provider = providerOf(url);
  if (provider) {
    url.protocol = "https:";
    if (NO_MEETING.includes(url.pathname) && !url.search && !url.hash)
      return { provider, problem: `هذا عنوان موقع ${PROVIDER[provider]} لا رابط اجتماع` };
  } else if (url.protocol !== "https:") return { problem: "الرابط يبدأ بـ https://" };
  return { url: url.href, provider };
}
