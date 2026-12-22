import { ROUTE_ACCESS } from "./access";

/** The sections of the portal, from its own list of pages: a notification of a page added later
 *  opens it without a second list to keep (RD-039: «/deletion-requests» was missing here). */
const SECTIONS = new Set(Object.keys(ROUTE_ACCESS).map((path) => path.split("/")[1]));

export function isBuiltPath(path: string): boolean {
  return path.startsWith("/") && SECTIONS.has(path.split(/[/?#]/)[1]);
}
