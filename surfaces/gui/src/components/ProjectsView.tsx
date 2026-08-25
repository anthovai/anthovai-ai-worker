import { useMemo, useState } from "react";
import type { RecentWorkspace } from "../api";
import type { SessionInfo } from "../types";
import { Icon } from "./Icon";
import { baseName } from "../paths";

// The Projects surface. A project here is a folder the workers may read and write in, plus the
// conversations that happened inside it — so a card's useful content is how much work lives in
// it and when it was last touched, not the path.
//
// Sits behind a nav row rather than inside the sidebar: a list of folders in a 300px column can
// only show names, and names are the least useful thing about a project.

interface ProjectRow {
  path: string;
  name: string;
  exists: boolean;
  sessions: number;
  attention: number;
  lastActivity: number | null;
}

function relative(ts: number | null): string {
  if (!ts) return "no activity yet";
  const n = Math.max(0, Math.round((Date.now() - ts) / 1000));
  if (n < 45) return "just now";
  const mins = Math.round(n / 60);
  if (mins < 60) return `${mins}m ago`;
  const hrs = Math.round(n / 3600);
  if (hrs < 24) return `${hrs}h ago`;
  const days = Math.round(n / 86400);
  return days < 30 ? `${days}d ago` : `${Math.round(days / 30)}mo ago`;
}

export function ProjectsView({
  projects,
  sessions,
  activeWorkspace,
  onOpenProject,
  onNewProject,
}: {
  projects: RecentWorkspace[];
  sessions: SessionInfo[];
  activeWorkspace: string;
  onOpenProject: (path: string) => void;
  onNewProject: () => void;
}) {
  const [query, setQuery] = useState("");

  const rows = useMemo<ProjectRow[]>(() => {
    const live = sessions.filter((s) => !s.archived);
    return projects
      .map((p) => {
        const mine = live.filter((s) => s.workspace === p.path);
        const stamps = mine
          .map((s) => (s.updated_at ? Date.parse(s.updated_at) : NaN))
          .filter((n) => !Number.isNaN(n));
        return {
          path: p.path,
          name: p.name || baseName(p.path),
          exists: p.exists,
          sessions: mine.length,
          attention: mine.reduce((n, s) => n + (s.attention || 0), 0),
          lastActivity: stamps.length ? Math.max(...stamps) : null,
        };
      })
      .sort((a, b) => (b.lastActivity || 0) - (a.lastActivity || 0));
  }, [projects, sessions]);

  const shown = useMemo(() => {
    const q = query.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((r) => r.name.toLowerCase().includes(q) || r.path.toLowerCase().includes(q));
  }, [rows, query]);

  return (
    <div className="pv">
      <header className="pv-head">
        <h1 className="pv-title">Projects</h1>
        <div className="pv-actions">
          <label className="pv-search">
            <Icon name="search" size={14} />
            <input
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder="Search projects"
              aria-label="Search projects"
            />
          </label>
          <button className="pv-new" onClick={onNewProject} data-testid="projects-new">
            New project
          </button>
        </div>
      </header>

      {rows.length === 0 ? (
        <div className="pv-empty" data-testid="projects-empty">
          <Icon name="folder" size={28} />
          <h2>No projects yet</h2>
          <p>
            A project is a folder your workers may read and write in, with its conversations kept
            together. Start one and the work has somewhere to live.
          </p>
          <button className="pv-new" onClick={onNewProject}>
            New project
          </button>
        </div>
      ) : shown.length === 0 ? (
        <p className="pv-none">Nothing matches “{query}”.</p>
      ) : (
        <div className="pv-grid">
          {shown.map((p) => (
            <button
              key={p.path}
              className={"pv-card" + (p.path === activeWorkspace ? " on" : "")}
              onClick={() => onOpenProject(p.path)}
              title={p.path}
            >
              <span className="pv-card-head">
                <Icon name="folder" size={15} />
                <span className="pv-card-name">{p.name}</span>
                {!p.exists && <span className="pv-missing">missing</span>}
              </span>
              <span className="pv-card-path">{p.path}</span>
              <span className="pv-card-facts">
                <span>{p.sessions === 1 ? "1 conversation" : `${p.sessions} conversations`}</span>
                <span>{relative(p.lastActivity)}</span>
                {p.attention > 0 && (
                  <span className="pv-attn">{p.attention} awaiting you</span>
                )}
              </span>
            </button>
          ))}
        </div>
      )}
    </div>
  );
}
