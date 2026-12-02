import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";

import { install, listenForInstallOffer, useInstallOffer } from "./install";

function offerEvent(outcome: "accepted" | "dismissed") {
  const event = new Event("beforeinstallprompt", { cancelable: true });
  return Object.assign(event, {
    prompt: vi.fn(() => Promise.resolve()),
    userChoice: Promise.resolve({ outcome }),
  });
}

describe("the browser's install offer", () => {
  const target = new EventTarget() as unknown as Window;
  listenForInstallOffer(target);

  it("is kept when it comes before the install page opens, and used once", async () => {
    const event = offerEvent("dismissed");
    target.dispatchEvent(event);
    expect(event.defaultPrevented).toBe(true);

    // The install page opens later: the offer is still there.
    const { result } = renderHook(() => useInstallOffer());
    expect(result.current.offer).toBe(event);

    let accepted = true;
    await act(async () => {
      accepted = await install();
    });
    expect(event.prompt).toHaveBeenCalledOnce();
    expect(accepted).toBe(false);
    expect(result.current.offer).toBeNull();
    expect(await install()).toBe(false);
  });

  it("says installed once the user accepts", async () => {
    target.dispatchEvent(offerEvent("accepted"));
    const { result } = renderHook(() => useInstallOffer());
    await act(async () => {
      await install();
    });
    expect(result.current.installed).toBe(true);
  });
});
