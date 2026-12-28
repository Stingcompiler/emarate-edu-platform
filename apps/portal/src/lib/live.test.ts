import { describe, expect, it } from "vitest";

import { readMeeting } from "./live";

describe("the meeting's link in what was pasted (owner, 2026-12-28)", () => {
  it("finds it in a whole invitation, with its password", () => {
    const invitation =
      "Topic: مراجعة  Join Zoom Meeting https://us05web.zoom.us/j/812?pwd=aB.1 Meeting ID: 812";
    expect(readMeeting(invitation)).toEqual({
      url: "https://us05web.zoom.us/j/812?pwd=aB.1",
      provider: "zoom",
    });
    expect(
      readMeeting("انظر https://example.org ثم https://meet.google.com/abc-defg-hij."),
    ).toEqual({
      url: "https://meet.google.com/abc-defg-hij",
      provider: "meet",
    });
  });

  it("completes a known address without https://", () => {
    expect(readMeeting("meet.google.com/abc-defg-hij").url).toBe(
      "https://meet.google.com/abc-defg-hij",
    );
    expect(readMeeting("http://zoom.us/j/1").url).toBe("https://zoom.us/j/1");
  });

  it("refuses what opens no meeting", () => {
    for (const text of [
      "",
      "zoom",
      "https://zoom.us",
      "https://meet.google.com/new",
      "http://a.test/x",
    ])
      expect(readMeeting(text).problem, text).toBeTruthy();
  });

  it("leaves another platform as it is", () => {
    expect(readMeeting("https://jitsi.example.org/room")).toEqual({
      url: "https://jitsi.example.org/room",
      provider: undefined,
    });
  });
});
