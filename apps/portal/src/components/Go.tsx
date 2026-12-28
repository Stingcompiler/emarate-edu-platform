import type { ReactNode } from "react";
import { Link } from "react-router";

/**
 * A link to a page of the portal, or straight to a meeting when there is one to open (``href``).
 * The meeting is a real link, never a tab opened by a script: only a tapped link makes a phone
 * open the Zoom, Meet or Teams app (owner, 2026-12-28).
 */
export function Go({
  to,
  href,
  className,
  tabIndex,
  children,
}: {
  to: string;
  href?: string;
  className?: string;
  tabIndex?: number;
  children: ReactNode;
}) {
  return href ? (
    <a
      href={href}
      target="_blank"
      rel="noopener noreferrer"
      className={className}
      tabIndex={tabIndex}
    >
      {children}
    </a>
  ) : (
    <Link to={to} className={className} tabIndex={tabIndex}>
      {children}
    </Link>
  );
}
