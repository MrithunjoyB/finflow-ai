import { ArrowLeft } from "lucide-react";
import { Link, useLocation } from "react-router-dom";

const missionPages = [
  { label: "Overview", path: "/project-overview" },
  { label: "Builder", path: "/builder-profile" },
  { label: "Architecture", path: "/system-architecture" },
  { label: "Demo / Live", path: "/demo-live-mode" },
  { label: "Why It Matters", path: "/why-this-matters" }
];

type MissionPageNavProps = {
  className?: string;
  rightLabel?: string;
};

export default function MissionPageNav({ className = "", rightLabel = "FinFlow AI Corporation" }: MissionPageNavProps) {
  const { pathname } = useLocation();

  return (
    <nav className={`mission-page-nav ${className}`}>
      <Link className="route-home-link mission-page-home" to="/">
        <ArrowLeft className="h-4 w-4" /> Back to FinFlow Home
      </Link>

      <div className="mission-page-links" aria-label="Mission Control pages">
        {missionPages.map((page) => {
          const active = pathname === page.path;
          return (
            <Link className={`mission-page-link ${active ? "active" : ""}`} to={page.path} key={page.path} aria-current={active ? "page" : undefined}>
              <span>{page.label}</span>
            </Link>
          );
        })}
      </div>

      <span className="mission-status-pill mission-page-status">{rightLabel}</span>
    </nav>
  );
}
