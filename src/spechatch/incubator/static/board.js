/* SpecHatch Enterprise Live Spec Board & Dependency Graph Client (E-0009 / 000122)
 * Zero-XSS guarantee: strictly DOM APIs (createElement / createElementNS / textContent).
 */
(function () {
  "use strict";

  const SVG_NS = "http://www.w3.org/2000/svg";
  const STATUS_CLASSES = new Set([
    "draft",
    "clarified",
    "approved",
    "in_progress",
    "in_review",
    "done",
    "blocked",
    "deferred",
    "wont_fix",
    "abandoned",
    "superseded",
  ]);
  const ALWAYS_EXPANDED_STATUSES = new Set([
    "draft",
    "clarified",
    "approved",
    "in_progress",
    "in_review",
  ]);
  function isCollapsibleStatus(st) {
    return !ALWAYS_EXPANDED_STATUSES.has(st);
  }
  const KIND_CLASSES = new Set([
    "epic",
    "spec",
    "bugfix",
    "hotfix",
    "brainstorm",
    "nice-to-have",
    "code-review",
    "decision",
  ]);
  const BOARD_FILTER_KINDS = [
    "epic",
    "spec",
    "bugfix",
    "hotfix",
    "brainstorm",
    "nice-to-have",
    "code-review",
  ];
  const STATUS_HEX = {
    draft: "#94a3b8",
    clarified: "#6366f1",
    approved: "#06b6d4",
    in_progress: "#f59e0b",
    in_review: "#8b5cf6",
    done: "#10b981",
    blocked: "#f43f5e",
    deferred: "#64748b",
    wont_fix: "#64748b",
    abandoned: "#64748b",
    superseded: "#64748b",
  };

  const state = {
    slug: "",
    data: null,
    view: "board",
    theme: "dark",
    search: "",
    epicFilter: "",
    kindFilter: "",
    onlyRegressed: false,
    onlyLeased: false,
    doneCollapsed: null,
    collapsedCols: {},
    doneSort: "desc",
    selectedId: null,
    pulsedIds: new Set(),
    sseState: "connecting",
    localMode: false,
    localFingerprint: null,
    localPollTimer: null,
    graphTransform: { x: 24, y: 24, scale: 1 },
    hoveredId: null,
  };

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined && text !== null) node.textContent = String(text);
    return node;
  }

  function svgEl(tag, attrs) {
    const node = document.createElementNS(SVG_NS, tag);
    if (attrs) {
      for (const [k, v] of Object.entries(attrs)) {
        node.setAttribute(k, String(v));
      }
    }
    return node;
  }

  function makeIcon(pathData, size) {
    const s = size || 13;
    const svg = svgEl("svg", {
      width: s,
      height: s,
      viewBox: "0 0 24 24",
      fill: "none",
      stroke: "currentColor",
      "stroke-width": "2",
      "stroke-linecap": "round",
      "stroke-linejoin": "round",
      "aria-hidden": "true",
    });
    const path = svgEl("path", { d: pathData });
    svg.appendChild(path);
    return svg;
  }

  const ICONS = {
    board: "M3 3h7v18H3zM14 3h7v11h-7z",
    graph: "M6 3v12M18 9a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM6 21a3 3 0 1 0 0-6 3 3 0 0 0 0 6zM18 9a9 9 0 0 1-9 9",
    decisions: "M12 3v18M4 7h16M4 17h16",
    lessons: "M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2z",
    refresh: "M21 12a9 9 0 1 1-3-6.7L21 8M21 3v5h-5",
    theme: "M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z",
    logout: "M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4M16 17l5-5-5-5M21 12H9",
    close: "M18 6L6 18M6 6l12 12",
    copy: "M8 4H6a2 2 0 0 0-2 2v12a2 2 0 0 0 2 2h8a2 2 0 0 0 2-2v-2M10 4h8a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2h-8a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2z",
    ext: "M18 13v6a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V8a2 2 0 0 1 2-2h6M15 3h6v6M10 14L21 3",
    epic: "M12 2L2 7l10 5 10-5-10-5zM2 17l10 5 10-5M2 12l10 5 10-5",
    spec: "M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z",
    bugfix: "M8 2l1.88 1.88M14.12 3.88L16 2M9 7.13v-1a3 3 0 1 1 6 0v1M12 20c-3.3 0-6-2.7-6-6v-3a4 4 0 0 1 4-4h4a4 4 0 0 1 4 4v3c0 3.3-2.7 6-6 6z",
    hotfix: "M13 2L3 14h9l-1 8 10-12h-9l1-8z",
    brainstorm: "M9 18h6M10 22h4M12 2a7 7 0 0 0-4 12.7V17h8v-2.3A7 7 0 0 0 12 2z",
    "nice-to-have": "M12 2l3.1 6.3 6.9 1-5 4.9 1.2 6.8L12 17.8 5.8 21 7 14.2 2 9.3l6.9-1L12 2z",
    "code-review": "M9 11l3 3L22 4M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11",
  };

  function statusClass(st) {
    return STATUS_CLASSES.has(st) ? "st-" + st : "st-custom";
  }

  function kindClass(kd) {
    return KIND_CLASSES.has(kd) ? "kd-" + kd : "kd-spec";
  }

  function safeHttpUrl(raw) {
    try {
      const parsed = new URL(String(raw));
      if (parsed.protocol === "https:" || parsed.protocol === "http:") {
        return parsed.href;
      }
    } catch (_err) {
      return null;
    }
    return null;
  }

  function extractSlugFromPath() {
    const match = window.location.pathname.match(/^\/ui\/projects\/([^/]+)\/board/);
    return match ? decodeURIComponent(match[1]) : "";
  }

  function filteredNodes() {
    if (!state.data) return [];
    const q = state.search.trim().toLowerCase();
    return state.data.nodes.filter((n) => {
      if (state.epicFilter && n.epic_id !== state.epicFilter && n.id !== state.epicFilter) {
        return false;
      }
      if (state.kindFilter && n.kind !== state.kindFilter) return false;
      if (state.onlyRegressed && !(n.health === "regressed" || n.test_status === "failed")) {
        return false;
      }
      if (state.onlyLeased && !n.lease) return false;
      if (q) {
        const hay = [
          n.id,
          n.title,
          n.kind,
          n.status,
          n.epic_id || "",
          n.version || "",
          ...(n.links || []).map((l) => l.ref + " " + l.provider),
        ]
          .join(" ")
          .toLowerCase();
        if (!hay.includes(q)) return false;
      }
      return true;
    });
  }

  function buildCard(node) {
    const isDimmed =
      node.status === "wont_fix" || node.status === "abandoned" || node.status === "superseded";
    const cls = [
      "sh-card",
      statusClass(node.status),
      isDimmed ? "dimmed" : "",
      state.selectedId === node.id ? "selected" : "",
      state.pulsedIds.has(node.id) ? "pulse" : "",
    ]
      .filter(Boolean)
      .join(" ");

    const card = el("article", cls);
    card.setAttribute("tabindex", "0");

    const top = el("div", "sh-card-top");
    const idWrap = el("div", "sh-card-id-wrap");
    const kBadge = el("span", "sh-kind-badge " + kindClass(node.kind));
    kBadge.appendChild(makeIcon(ICONS[node.kind] || ICONS.spec, 11));
    kBadge.appendChild(el("span", "", node.kind));
    idWrap.appendChild(kBadge);
    idWrap.appendChild(el("span", "sh-id", node.id));
    top.appendChild(idWrap);

    const healthKey =
      node.health === "regressed" || node.test_status === "failed"
        ? "regressed"
        : node.health === "healthy" || node.test_status === "passed"
          ? "healthy"
          : "untested";
    const hDot = el("span", "sh-health-dot sh-health-" + healthKey);
    hDot.title = "Tests: " + healthKey;
    top.appendChild(hDot);
    card.appendChild(top);

    card.appendChild(el("div", "sh-card-title", node.title));

    if (node.tasks_total > 0) {
      const pct = Math.round((node.tasks_done / node.tasks_total) * 100);
      const bar = el("div", "sh-progress");
      const fill = el("div", "sh-progress-fill");
      fill.style.width = pct + "%";
      bar.appendChild(fill);
      card.appendChild(bar);
    }

    const meta = el("div", "sh-card-meta");
    if (node.epic_id) meta.appendChild(el("span", "sh-chip sh-pill-mono", node.epic_id));
    if (node.version) meta.appendChild(el("span", "sh-chip sh-pill-mono", "v" + node.version));
    const displayPts =
      node.kind === "epic" && node.epic_points_total != null
        ? node.epic_points_total
        : node.estimate;
    if (displayPts != null) {
      meta.appendChild(el("span", "sh-chip sh-chip-points sh-pill-mono", displayPts + " pts"));
    }
    if (node.tasks_total > 0) {
      meta.appendChild(el("span", "sh-chip", node.tasks_done + "/" + node.tasks_total + " tasks"));
    }
    if (node.lease) {
      meta.appendChild(el("span", "sh-chip sh-chip-lease", "claimed: " + node.lease.claimed_by));
    }
    if (healthKey === "regressed") {
      meta.appendChild(el("span", "sh-chip sh-chip-regressed", "regressed"));
    }
    const activeRuns = (state.data && state.data.active_test_runs) || [];
    const matchingRegRuns = activeRuns.filter(
      (r) =>
        r.mode === "regression" &&
        ((Array.isArray(r.target_spec_ids) && r.target_spec_ids.includes(node.id)) ||
          (healthKey === "regressed" && (!r.target_spec_ids || r.target_spec_ids.length === 0)))
    );
    if (matchingRegRuns.length > 0) {
      const actors = Array.from(new Set(matchingRegRuns.map((r) => "@" + r.actor))).join(", ");
      const badge = el("span", "sh-chip sh-card-testing");
      badge.appendChild(el("span", "sh-spinner sh-spinner--sm"));
      badge.appendChild(el("span", "", "testing " + actors));
      meta.appendChild(badge);
    }
    if (node.needs_revalidation) {
      const staleLabel =
        node.stale_upstream_ids && node.stale_upstream_ids.length
          ? "stale (" + node.stale_upstream_ids.join(", ") + ")"
          : "needs revalidation";
      meta.appendChild(el("span", "sh-chip sh-chip-stale", staleLabel));
    }
    if (node.needs_human) {
      const nhLabel = node.repair_verdict ? "needs human (" + node.repair_verdict + ")" : "needs human";
      meta.appendChild(el("span", "sh-chip sh-chip-needs-human", nhLabel));
    }
    for (const lk of (node.links || []).slice(0, 2)) {
      meta.appendChild(el("span", "sh-chip sh-pill-mono", lk.ref));
    }
    if (meta.childNodes.length > 0) card.appendChild(meta);

    const openInspector = () => {
      state.selectedId = node.id;
      render();
    };
    card.addEventListener("click", openInspector);
    card.addEventListener("keydown", (ev) => {
      if (ev.key === "Enter" || ev.key === " ") {
        ev.preventDefault();
        openInspector();
      }
    });
    return card;
  }

  function compareSpecIds(a, b, direction) {
    const idA = String(a && a.id != null ? a.id : "");
    const idB = String(b && b.id != null ? b.id : "");
    let cmp = idA.localeCompare(idB, undefined, { numeric: true, sensitivity: "base" });
    if (cmp === 0 && idA !== idB) {
      cmp = idA < idB ? -1 : 1;
    }
    return direction === "asc" ? cmp : -cmp;
  }

  function isColumnCollapsed(st, items) {
    if (!isCollapsibleStatus(st)) return false;
    if (!Object.prototype.hasOwnProperty.call(state.collapsedCols, st)) {
      const initial = st === "done" ? items.length > 10 : true;
      state.collapsedCols[st] = initial;
      if (st === "done") state.doneCollapsed = initial;
    }
    return Boolean(state.collapsedCols[st]);
  }

  function setColumnCollapsed(st, collapsed) {
    const next = Boolean(collapsed);
    state.collapsedCols[st] = next;
    if (st === "done") state.doneCollapsed = next;
  }

  function renderBoardView(container, nodes) {
    const board = el("div", "sh-board");
    if (!nodes.length) {
      const empty = el("div", "sh-empty");
      empty.appendChild(el("h2", "", "No matching specifications"));
      empty.appendChild(el("p", "", "Try clearing filters or syncing specs to the Incubator."));
      board.appendChild(empty);
      container.appendChild(board);
      return;
    }

    const byStatus = new Map();
    for (const st of state.data.statuses) byStatus.set(st, []);
    for (const n of nodes) {
      if (!byStatus.has(n.status)) byStatus.set(n.status, []);
      byStatus.get(n.status).push(n);
    }

    for (const [st, items] of byStatus.entries()) {
      const isDone = st === "done";
      const isCollapsible = isCollapsibleStatus(st);
      const collapsed = isColumnCollapsed(st, items);
      const col = el("section", "sh-col" + (collapsed ? " collapsed" : ""));
      const label = st.replace(/_/g, " ");

      const head = el("div", "sh-col-header");
      const titleWrap = el("div", "sh-col-title-wrap");
      titleWrap.appendChild(el("span", "sh-col-dot " + statusClass(st)));
      titleWrap.appendChild(el("span", "sh-col-name", label));
      titleWrap.appendChild(el("span", "sh-col-count", items.length));
      head.appendChild(titleWrap);

      if (isCollapsible) {
        const colActions = el("div", "sh-col-actions");
        if (isDone && !collapsed) {
          const isAsc = state.doneSort === "asc";
          const sortBtn = el("button", "sh-btn sh-col-sort-btn", isAsc ? "ID \u2191" : "ID \u2193");
          sortBtn.type = "button";
          sortBtn.setAttribute("data-sort-dir", state.doneSort);
          sortBtn.setAttribute(
            "aria-label",
            isAsc
              ? "Sort Done column by Spec ID descending"
              : "Sort Done column by Spec ID ascending"
          );
          sortBtn.title = isAsc
            ? "Sorted by Spec ID ascending (click for descending)"
            : "Sorted by Spec ID descending (click for ascending)";
          sortBtn.addEventListener("click", (ev) => {
            ev.stopPropagation();
            state.doneSort = state.doneSort === "asc" ? "desc" : "asc";
            render();
          });
          colActions.appendChild(sortBtn);
        }

        const toggleBtn = el("button", "sh-btn sh-col-collapse-btn", collapsed ? "+" : "-");
        toggleBtn.type = "button";
        toggleBtn.setAttribute("aria-expanded", collapsed ? "false" : "true");
        toggleBtn.setAttribute(
          "aria-label",
          collapsed ? "Expand " + label + " column" : "Collapse " + label + " column"
        );
        toggleBtn.title = collapsed ? "Expand " + label + " column" : "Collapse " + label + " column";
        toggleBtn.addEventListener("click", (ev) => {
          ev.stopPropagation();
          setColumnCollapsed(st, !collapsed);
          render();
        });
        colActions.appendChild(toggleBtn);
        head.appendChild(colActions);
        if (collapsed) {
          col.addEventListener("click", () => {
            setColumnCollapsed(st, false);
            render();
          });
        }
      }
      col.appendChild(head);

      const orderedItems = isDone
        ? items.slice().sort((a, b) => compareSpecIds(a, b, state.doneSort))
        : items;

      const body = el("div", "sh-col-body");
      for (const item of orderedItems) {
        body.appendChild(buildCard(item));
      }
      col.appendChild(body);
      board.appendChild(col);
    }

    container.appendChild(board);
  }

  function renderGraphView(container, nodes) {
    const wrap = el("div", "sh-graph-wrap");
    if (!nodes.length) {
      const empty = el("div", "sh-empty");
      empty.appendChild(el("h2", "", "No nodes to display"));
      empty.appendChild(el("p", "", "Adjust filters to inspect specification dependencies."));
      wrap.appendChild(empty);
      container.appendChild(wrap);
      return;
    }

    const nodeIds = new Set(nodes.map((n) => n.id));
    const edges = (state.data.edges || []).filter(
      (e) => nodeIds.has(e.source) && nodeIds.has(e.target)
    );

    // Simple deterministic layered topological layout
    const depth = new Map();
    const incoming = new Map();
    for (const n of nodes) {
      depth.set(n.id, n.kind === "epic" ? 0 : 1);
      incoming.set(n.id, []);
    }
    for (const e of edges) {
      incoming.get(e.target).push(e.source);
    }
    for (let pass = 0; pass < 6; pass++) {
      for (const e of edges) {
        const nextD = (depth.get(e.source) || 0) + 1;
        if (nextD > (depth.get(e.target) || 0)) {
          depth.set(e.target, nextD);
        }
      }
    }

    const layers = new Map();
    for (const n of nodes) {
      const d = depth.get(n.id) || 0;
      if (!layers.has(d)) layers.set(d, []);
      layers.get(d).push(n);
    }

    const NODE_W = 230;
    const NODE_H = 68;
    const COL_GAP = 72;
    const ROW_GAP = 22;
    const pos = new Map();
    const sortedDepths = Array.from(layers.keys()).sort((a, b) => a - b);
    for (const d of sortedDepths) {
      const list = layers.get(d);
      list.forEach((n, idx) => {
        pos.set(n.id, {
          x: d * (NODE_W + COL_GAP),
          y: idx * (NODE_H + ROW_GAP),
        });
      });
    }

    // Related lineage set when hovering a node
    const lineage = new Set();
    if (state.hoveredId && nodeIds.has(state.hoveredId)) {
      lineage.add(state.hoveredId);
      for (const e of edges) {
        if (e.source === state.hoveredId) lineage.add(e.target);
        if (e.target === state.hoveredId) lineage.add(e.source);
      }
    }

    const svg = svgEl("svg", { class: "sh-graph-svg" });
    const vp = svgEl("g", {
      transform:
        "translate(" +
        state.graphTransform.x +
        "," +
        state.graphTransform.y +
        ") scale(" +
        state.graphTransform.scale +
        ")",
    });

    for (const e of edges) {
      const a = pos.get(e.source);
      const b = pos.get(e.target);
      if (!a || !b) continue;
      const x1 = a.x + NODE_W;
      const y1 = a.y + NODE_H / 2;
      const x2 = b.x;
      const y2 = b.y + NODE_H / 2;
      const midX = (x1 + x2) / 2;
      const dStr = "M " + x1 + " " + y1 + " C " + midX + " " + y1 + ", " + midX + " " + y2 + ", " + x2 + " " + y2;
      const isHi = lineage.size > 0 && lineage.has(e.source) && lineage.has(e.target);
      const isFaded = lineage.size > 0 && !isHi;
      const edgeCls = ["sh-edge", e.kind, isHi ? "highlight" : "", isFaded ? "faded" : ""]
        .filter(Boolean)
        .join(" ");
      vp.appendChild(svgEl("path", { d: dStr, class: edgeCls }));
    }

    for (const n of nodes) {
      const p = pos.get(n.id);
      if (!p) continue;
      const faded = lineage.size > 0 && !lineage.has(n.id);
      const gCls = [
        "sh-gnode",
        state.selectedId === n.id ? "selected" : "",
        faded ? "faded" : "",
      ]
        .filter(Boolean)
        .join(" ");
      const g = svgEl("g", { class: gCls, transform: "translate(" + p.x + "," + p.y + ")" });

      g.appendChild(svgEl("rect", { width: NODE_W, height: NODE_H, rx: 8, class: "sh-gnode-bg" }));
      g.appendChild(
        svgEl("rect", {
          width: 4,
          height: NODE_H,
          rx: 2,
          fill: STATUS_HEX[n.status] || "#6366f1",
        })
      );

      const idTxt = svgEl("text", { x: 12, y: 20, class: "sh-gnode-id" });
      idTxt.textContent = n.id + "  [" + n.kind + "]";
      g.appendChild(idTxt);

      const titleTxt = svgEl("text", { x: 12, y: 40, class: "sh-gnode-title" });
      titleTxt.textContent = n.title.length > 28 ? n.title.slice(0, 27) + "..." : n.title;
      g.appendChild(titleTxt);

      const metaTxt = svgEl("text", { x: 12, y: 57, class: "sh-gnode-meta" });
      metaTxt.textContent =
        n.status + (n.version ? " · v" + n.version : "") + (n.lease ? " · claimed" : "");
      g.appendChild(metaTxt);

      g.addEventListener("click", () => {
        state.selectedId = n.id;
        render();
      });
      g.addEventListener("mouseenter", () => {
        if (state.hoveredId !== n.id) {
          state.hoveredId = n.id;
          render();
        }
      });
      g.addEventListener("mouseleave", () => {
        if (state.hoveredId !== null) {
          state.hoveredId = null;
          render();
        }
      });
      vp.appendChild(g);
    }

    svg.appendChild(vp);

    // Pan & wheel zoom
    let dragging = false;
    let startX = 0;
    let startY = 0;
    svg.addEventListener("mousedown", (ev) => {
      if (ev.target !== svg) return;
      dragging = true;
      startX = ev.clientX - state.graphTransform.x;
      startY = ev.clientY - state.graphTransform.y;
    });
    window.addEventListener("mousemove", (ev) => {
      if (!dragging) return;
      state.graphTransform.x = ev.clientX - startX;
      state.graphTransform.y = ev.clientY - startY;
      vp.setAttribute(
        "transform",
        "translate(" +
          state.graphTransform.x +
          "," +
          state.graphTransform.y +
          ") scale(" +
          state.graphTransform.scale +
          ")"
      );
    });
    window.addEventListener("mouseup", () => {
      dragging = false;
    });
    svg.addEventListener(
      "wheel",
      (ev) => {
        ev.preventDefault();
        const factor = ev.deltaY < 0 ? 1.1 : 0.9;
        state.graphTransform.scale = Math.max(0.35, Math.min(2.2, state.graphTransform.scale * factor));
        vp.setAttribute(
          "transform",
          "translate(" +
            state.graphTransform.x +
            "," +
            state.graphTransform.y +
            ") scale(" +
            state.graphTransform.scale +
            ")"
        );
      },
      { passive: false }
    );

    const ctrls = el("div", "sh-graph-controls");
    const zoomIn = el("button", "sh-btn", "+");
    zoomIn.type = "button";
    zoomIn.addEventListener("click", () => {
      state.graphTransform.scale = Math.min(2.2, state.graphTransform.scale * 1.15);
      render();
    });
    const zoomOut = el("button", "sh-btn", "-");
    zoomOut.type = "button";
    zoomOut.addEventListener("click", () => {
      state.graphTransform.scale = Math.max(0.35, state.graphTransform.scale * 0.85);
      render();
    });
    const resetBtn = el("button", "sh-btn", "Fit");
    resetBtn.type = "button";
    resetBtn.addEventListener("click", () => {
      state.graphTransform = { x: 24, y: 24, scale: 1 };
      render();
    });
    ctrls.appendChild(zoomIn);
    ctrls.appendChild(zoomOut);
    ctrls.appendChild(resetBtn);

    wrap.appendChild(svg);
    wrap.appendChild(ctrls);
    container.appendChild(wrap);
  }

  function renderDecisionsView(container) {
    const grid = el("div", "sh-decisions");
    const decs = (state.data && state.data.decisions) || [];
    if (!decs.length) {
      const empty = el("div", "sh-empty");
      empty.appendChild(el("h2", "", "No architectural decisions recorded"));
      empty.appendChild(el("p", "", "Use 'spechatch decisions add -i' to record DEC-* decisions."));
      grid.appendChild(empty);
      container.appendChild(grid);
      return;
    }

    for (const d of decs) {
      const card = el("article", "sh-dec-card");
      const top = el("div", "sh-card-top");
      top.appendChild(el("span", "sh-kind-badge kd-decision", d.id));
      top.appendChild(el("span", "sh-pill", d.status));
      card.appendChild(top);
      card.appendChild(el("div", "sh-card-title", d.choice));
      if (d.reason) card.appendChild(el("div", "sh-dec-reason", d.reason));
      if (d.rejected && d.rejected.length) {
        card.appendChild(el("div", "sh-chip", "Rejected: " + d.rejected.join(", ")));
      }
      if (d.scope && d.scope.length) {
        card.appendChild(el("div", "sh-chip sh-pill-mono", "Scope: " + d.scope.join(", ")));
      }
      grid.appendChild(card);
    }
    container.appendChild(grid);
  }

  function renderLessonsView(container) {
    const grid = el("div", "sh-decisions");
    const rawLessons = (state.data && state.data.lessons) || [];
    const q = (state.search || "").trim().toLowerCase();
    const lessons = rawLessons.filter((l) => {
      if (!q) return true;
      return (
        (l.id || "").toLowerCase().includes(q) ||
        (l.title || "").toLowerCase().includes(q) ||
        (l.source_spec || "").toLowerCase().includes(q) ||
        (l.tags || []).some((t) => t.toLowerCase().includes(q)) ||
        (l.scope || []).some((s) => s.toLowerCase().includes(q))
      );
    });
    if (!lessons.length) {
      const empty = el("div", "sh-empty");
      empty.appendChild(
        el("h2", "", rawLessons.length ? "No lessons match current search" : "No lessons learned recorded")
      );
      empty.appendChild(
        el("p", "", "Use 'spechatch lessons add --title ...' to capture retrospective LL-* lessons.")
      );
      grid.appendChild(empty);
      container.appendChild(grid);
      return;
    }

    for (const l of lessons) {
      const card = el("article", "sh-dec-card sh-lesson-card");
      const top = el("div", "sh-card-top");
      top.appendChild(el("span", "sh-kind-badge kd-lesson", l.id));
      const badges = el("div", "sh-actions");
      badges.appendChild(el("span", "sh-pill sh-sev-" + (l.severity || "medium"), l.severity || "medium"));
      badges.appendChild(el("span", "sh-pill", l.status || "active"));
      top.appendChild(badges);
      card.appendChild(top);
      card.appendChild(el("div", "sh-card-title", l.title));
      if (l.source_spec) {
        card.appendChild(el("div", "sh-chip sh-pill-mono", "Source: " + l.source_spec));
      }
      if (l.scope && l.scope.length) {
        card.appendChild(el("div", "sh-chip sh-pill-mono", "Scope: " + l.scope.join(", ")));
      }
      if (l.tags && l.tags.length) {
        card.appendChild(el("div", "sh-chip", "Tags: " + l.tags.join(", ")));
      }
      if (l.promoted_to) {
        card.appendChild(el("div", "sh-chip sh-pill-mono", "Promoted to: " + l.promoted_to));
      }
      grid.appendChild(card);
    }
    container.appendChild(grid);
  }

  function renderDrawer(container) {
    const drawer = el("aside", "sh-drawer" + (state.selectedId ? "" : " hidden"));
    if (!state.selectedId || !state.data) {
      container.appendChild(drawer);
      return;
    }
    const node = state.data.nodes.find((n) => n.id === state.selectedId);
    if (!node) {
      state.selectedId = null;
      drawer.classList.add("hidden");
      container.appendChild(drawer);
      return;
    }

    const head = el("div", "sh-drawer-head");
    const headLeft = el("div", "sh-card-id-wrap");
    headLeft.appendChild(el("span", "sh-kind-badge " + kindClass(node.kind), node.kind));
    headLeft.appendChild(el("span", "sh-id", node.id));
    head.appendChild(headLeft);

    const headRight = el("div", "sh-actions");
    const copyBtn = el("button", "sh-btn");
    copyBtn.type = "button";
    copyBtn.appendChild(makeIcon(ICONS.copy, 12));
    copyBtn.appendChild(el("span", "", "Copy ID"));
    copyBtn.addEventListener("click", () => {
      if (navigator.clipboard && navigator.clipboard.writeText) {
        navigator.clipboard.writeText(node.id).catch(() => {});
      }
    });
    const closeBtn = el("button", "sh-btn");
    closeBtn.type = "button";
    closeBtn.title = "Close (Esc)";
    closeBtn.appendChild(makeIcon(ICONS.close, 12));
    closeBtn.addEventListener("click", () => {
      state.selectedId = null;
      render();
    });
    headRight.appendChild(copyBtn);
    headRight.appendChild(closeBtn);
    head.appendChild(headRight);
    drawer.appendChild(head);

    const body = el("div", "sh-drawer-body");
    body.appendChild(el("h2", "sh-drawer-title", node.title));

    const badges = el("div", "sh-card-meta");
    badges.appendChild(el("span", "sh-status-pill " + statusClass(node.status), node.status));
    if (node.version) badges.appendChild(el("span", "sh-pill sh-pill-mono", "v" + node.version));
    if (node.epic_id) badges.appendChild(el("span", "sh-pill sh-pill-mono", "Epic " + node.epic_id));
    body.appendChild(badges);

    const kv = el("div", "sh-kv-grid");
    const addKv = (label, value) => {
      const box = el("div", "sh-kv");
      box.appendChild(el("div", "sh-section-lbl", label));
      box.appendChild(el("div", "", value));
      kv.appendChild(box);
    };
    addKv("Tasks", node.tasks_total ? node.tasks_done + " / " + node.tasks_total : "n/a");
    const drawerPts =
      node.kind === "epic" && node.epic_points_total != null
        ? node.epic_points_total
        : node.estimate;
    if (drawerPts != null) {
      addKv("Estimate", drawerPts + " pts");
    }
    addKv("Test Health", node.health + " (" + node.test_status + ")");
    addKv("Owner", node.owner || "unassigned");
    addKv("Active Lease", node.lease ? node.lease.claimed_by : "none");
    body.appendChild(kv);

    if (node.closed_reason) {
      const box = el("div", "sh-kv");
      box.appendChild(el("div", "sh-section-lbl", "Closed Reason"));
      box.appendChild(el("div", "", node.closed_reason));
      body.appendChild(box);
    }

    if (node.depends_on && node.depends_on.length) {
      const sec = el("div");
      sec.appendChild(el("div", "sh-section-lbl", "Depends On"));
      const list = el("div", "sh-card-meta");
      for (const dep of node.depends_on) {
        const depBtn = el("button", "sh-btn sh-pill-mono", dep);
        depBtn.type = "button";
        depBtn.addEventListener("click", () => {
          state.selectedId = dep;
          render();
        });
        list.appendChild(depBtn);
      }
      sec.appendChild(list);
      body.appendChild(sec);
    }

    if (node.links && node.links.length) {
      const sec = el("div");
      sec.appendChild(el("div", "sh-section-lbl", "External Links"));
      const list = el("div", "sh-link-list");
      for (const lk of node.links) {
        const safeUrl = safeHttpUrl(lk.url);
        if (safeUrl) {
          const a = el("a", "sh-ext-link");
          a.href = safeUrl;
          a.target = "_blank";
          a.rel = "noopener noreferrer";
          a.appendChild(el("span", "sh-pill-mono", lk.provider + " · " + lk.ref));
          a.appendChild(makeIcon(ICONS.ext, 12));
          list.appendChild(a);
        } else {
          list.appendChild(el("span", "sh-chip", lk.provider + " · " + lk.ref));
        }
      }
      sec.appendChild(list);
      body.appendChild(sec);
    }

    drawer.appendChild(body);
    container.appendChild(drawer);
  }

  function render() {
    document.documentElement.setAttribute("data-theme", state.theme);
    const root = document.getElementById("app");
    if (!root) return;
    while (root.firstChild) root.removeChild(root.firstChild);

    // Header
    const header = el("header", "sh-header");
    const brand = el("div", "sh-brand");
    const mark = el("span", "sh-logo-mark");
    const logoImg = el("img", "sh-logo-img");
    logoImg.src = "/ui/static/spechatch-icon.svg";
    logoImg.alt = "SpecHatch";
    logoImg.width = 24;
    logoImg.height = 24;
    mark.appendChild(logoImg);
    brand.appendChild(mark);
    const projName = state.data ? state.data.project.name : state.slug || "SpecHatch";
    brand.appendChild(el("span", "sh-project-name", projName));
    if (state.data && state.data.project.current_version) {
      brand.appendChild(el("span", "sh-pill sh-pill-mono", "v" + state.data.project.current_version));
    }
    const livePill = el("span", "sh-pill");
    const dotCls = state.localMode
      ? "sh-live-dot local"
      : state.sseState === "live"
        ? "sh-live-dot"
        : "sh-live-dot reconnecting";
    livePill.appendChild(el("span", dotCls));
    livePill.appendChild(
      el("span", "", state.localMode ? "Local" : state.sseState === "live" ? "Live" : "Reconnecting")
    );
    brand.appendChild(livePill);
    header.appendChild(brand);

    // View Switcher
    const seg = el("div", "sh-segmented");
    for (const [id, label, icon] of [
      ["board", "Board", ICONS.board],
      ["graph", "Graph", ICONS.graph],
      ["decisions", "Decisions", ICONS.decisions],
      ["lessons", "Lessons", ICONS.lessons],
    ]) {
      const btn = el("button", "sh-seg-btn" + (state.view === id ? " active" : ""));
      btn.type = "button";
      btn.appendChild(makeIcon(icon, 13));
      btn.appendChild(el("span", "", label));
      btn.addEventListener("click", () => {
        state.view = id;
        render();
      });
      seg.appendChild(btn);
    }
    header.appendChild(seg);

    // Right actions
    const actions = el("div", "sh-actions");
    const refBtn = el("button", "sh-btn");
    refBtn.type = "button";
    refBtn.appendChild(makeIcon(ICONS.refresh, 12));
    refBtn.appendChild(el("span", "", "Refresh"));
    refBtn.addEventListener("click", () => fetchBoardData(null));
    actions.appendChild(refBtn);

    const themeBtn = el("button", "sh-btn");
    themeBtn.type = "button";
    themeBtn.title = "Toggle dark/light theme";
    themeBtn.appendChild(makeIcon(ICONS.theme, 12));
    themeBtn.addEventListener("click", () => {
      state.theme = state.theme === "dark" ? "light" : "dark";
      render();
    });
    actions.appendChild(themeBtn);

    if (!state.localMode) {
      const outBtn = el("button", "sh-btn");
      outBtn.type = "button";
      outBtn.appendChild(makeIcon(ICONS.logout, 12));
      outBtn.appendChild(el("span", "", "Sign out"));
      outBtn.addEventListener("click", handleLogout);
      actions.appendChild(outBtn);
    }
    header.appendChild(actions);
    root.appendChild(header);

    // Subbar: KPIs + Filters
    const sub = el("div", "sh-subbar");
    const kpis = el("div", "sh-kpis");
    const sum = (state.data && state.data.summary) || {
      total: 0,
      done: 0,
      in_progress: 0,
      regressed: 0,
      active_leases: 0,
    };
    const pct = sum.total > 0 ? Math.round((sum.done / sum.total) * 100) : 0;
    const addKpi = (val, lbl, cls) => {
      const k = el("div", "sh-kpi");
      k.appendChild(el("span", "sh-kpi-val" + (cls ? " " + cls : ""), val));
      k.appendChild(el("span", "sh-kpi-lbl", lbl));
      kpis.appendChild(k);
    };
    addKpi(sum.total, "Total");
    addKpi(pct + "%", "Done", "success");
    addKpi(sum.in_progress, "In Progress");
    addKpi(sum.regressed, "Regressed", sum.regressed > 0 ? "danger" : "");
    addKpi(sum.active_leases, "Active Leases");
    sub.appendChild(kpis);

    const filters = el("div", "sh-filters");
    const searchInput = el("input", "sh-input");
    searchInput.type = "search";
    searchInput.placeholder = "Search specs, refs... (/)";
    searchInput.value = state.search;
    searchInput.id = "sh-search";
    searchInput.addEventListener("input", (ev) => {
      state.search = ev.target.value;
      render();
      const restored = document.getElementById("sh-search");
      if (restored) {
        restored.focus();
        restored.setSelectionRange(state.search.length, state.search.length);
      }
    });
    filters.appendChild(searchInput);

    // Epic filter
    const epicSel = el("select", "sh-select");
    epicSel.appendChild(el("option", "", "All Epics")).value = "";
    const epics = ((state.data && state.data.nodes) || []).filter((n) => n.kind === "epic");
    for (const ep of epics) {
      const opt = el("option", "", ep.id + " — " + ep.title.slice(0, 28));
      opt.value = ep.id;
      if (state.epicFilter === ep.id) opt.selected = true;
      epicSel.appendChild(opt);
    }
    epicSel.addEventListener("change", (ev) => {
      state.epicFilter = ev.target.value;
      render();
    });
    filters.appendChild(epicSel);

    // Kind filter
    const kindSel = el("select", "sh-select");
    kindSel.appendChild(el("option", "", "All Kinds")).value = "";
    const extraKinds = Array.from(
      new Set(
        ((state.data && state.data.nodes) || [])
          .map((n) => n && n.kind)
          .filter((kd) => kd && !BOARD_FILTER_KINDS.includes(kd))
      )
    ).sort();
    for (const kd of [...BOARD_FILTER_KINDS, ...extraKinds]) {
      const opt = el("option", "", kd);
      opt.value = kd;
      if (state.kindFilter === kd) opt.selected = true;
      kindSel.appendChild(opt);
    }
    kindSel.addEventListener("change", (ev) => {
      state.kindFilter = ev.target.value;
      render();
    });
    filters.appendChild(kindSel);

    const regBtn = el("button", "sh-btn" + (state.onlyRegressed ? " active" : ""), "Regressed");
    regBtn.type = "button";
    regBtn.addEventListener("click", () => {
      state.onlyRegressed = !state.onlyRegressed;
      render();
    });
    filters.appendChild(regBtn);

    const leaseBtn = el("button", "sh-btn" + (state.onlyLeased ? " active" : ""), "Leased");
    leaseBtn.type = "button";
    leaseBtn.addEventListener("click", () => {
      state.onlyLeased = !state.onlyLeased;
      render();
    });
    filters.appendChild(leaseBtn);

    sub.appendChild(filters);
    root.appendChild(sub);

    // Live Per-User Test Run & Regression Spinner Strip (000142)
    const activeRuns = (state.data && state.data.active_test_runs) || [];
    syncElapsedTimer(activeRuns.length > 0);
    if (activeRuns.length > 0) {
      const strip = el("div", "sh-run-strip");
      for (const run of activeRuns) {
        const isReg = run.mode === "regression";
        const pill = el(
          "div",
          "sh-run-pill " + (isReg ? "sh-run-pill--regression" : "sh-run-pill--standard")
        );
        pill.appendChild(el("span", "sh-spinner"));
        const modeText = isReg
          ? "regression" +
            (Array.isArray(run.target_spec_ids) && run.target_spec_ids.length
              ? " (" + run.target_spec_ids.length + ")"
              : "")
          : run.runner || "tests";
        const branchPart = run.branch ? " · " + run.branch : "";
        const elapsed = formatElapsedSeconds(run.started_at);
        const label = "@" + run.actor + " · " + modeText + branchPart;
        pill.appendChild(el("span", "sh-run-label", label));
        const timerEl = el("span", "sh-run-elapsed", elapsed);
        timerEl.setAttribute("data-started-at", run.started_at || "");
        pill.appendChild(timerEl);
        strip.appendChild(pill);
      }
      root.appendChild(strip);
    }

    // Main content + drawer
    const main = el("main", "sh-main");
    if (!state.data) {
      const loading = el("div", "sh-empty");
      loading.appendChild(el("h2", "", "Loading Spec Board..."));
      main.appendChild(loading);
    } else if (state.view === "board") {
      renderBoardView(main, filteredNodes());
    } else if (state.view === "graph") {
      renderGraphView(main, filteredNodes());
    } else if (state.view === "lessons") {
      renderLessonsView(main);
    } else {
      renderDecisionsView(main);
    }
    renderDrawer(main);
    root.appendChild(main);
  }

  let elapsedTimer = null;

  function formatElapsedSeconds(isoStr) {
    if (!isoStr) return "0s";
    const startedMs = Date.parse(isoStr);
    if (!Number.isFinite(startedMs)) return "0s";
    const secs = Math.max(0, Math.floor((Date.now() - startedMs) / 1000));
    if (secs < 60) return secs + "s";
    const mins = Math.floor(secs / 60);
    return mins + "m " + (secs % 60) + "s";
  }

  function syncElapsedTimer(hasActiveRuns) {
    if (hasActiveRuns && elapsedTimer === null) {
      elapsedTimer = window.setInterval(() => {
        const nodes = document.querySelectorAll(".sh-run-elapsed[data-started-at]");
        for (const elNode of nodes) {
          elNode.textContent = formatElapsedSeconds(elNode.getAttribute("data-started-at"));
        }
      }, 1000);
    } else if (!hasActiveRuns && elapsedTimer !== null) {
      window.clearInterval(elapsedTimer);
      elapsedTimer = null;
    }
  }

  const REFRESH_DEBOUNCE_MS = 150;
  let refreshTimer = null;
  let refreshInFlight = false;
  let refreshQueued = false;
  const pendingPulseIds = new Set();

  function scheduleBoardRefresh(specIds) {
    if (Array.isArray(specIds)) {
      for (const sid of specIds) {
        if (sid) pendingPulseIds.add(sid);
      }
    } else if (specIds) {
      pendingPulseIds.add(specIds);
    }
    if (refreshInFlight) {
      refreshQueued = true;
      return;
    }
    if (refreshTimer !== null) {
      window.clearTimeout(refreshTimer);
    }
    refreshTimer = window.setTimeout(() => {
      refreshTimer = null;
      const ids = Array.from(pendingPulseIds);
      pendingPulseIds.clear();
      fetchBoardData(ids);
    }, REFRESH_DEBOUNCE_MS);
  }

  async function fetchBoardData(pulseSpecIds) {
    if (refreshInFlight) {
      scheduleBoardRefresh(pulseSpecIds);
      return;
    }
    refreshInFlight = true;
    const pulseList = Array.isArray(pulseSpecIds)
      ? pulseSpecIds.filter(Boolean)
      : pulseSpecIds
        ? [pulseSpecIds]
        : [];
    try {
      const resp = await fetch(
        "/api/spechatch/v1/projects/" + encodeURIComponent(state.slug) + "/board/data",
        { credentials: "same-origin" }
      );
      if (resp.status === 401) {
        const root = document.getElementById("app");
        if (root) {
          while (root.firstChild) root.removeChild(root.firstChild);
          const box = el("div", "sh-empty");
          box.appendChild(el("h2", "", "Session expired"));
          box.appendChild(el("p", "", "Re-launch the board from your terminal via 'spechatch board'."));
          root.appendChild(box);
        }
        return;
      }
      if (!resp.ok) return;
      const payload = await resp.json();
      state.data = payload;
      if (payload.local_mode) state.localMode = true;
      if (payload.fingerprint) state.localFingerprint = payload.fingerprint;
      if (pulseList.length > 0) {
        for (const sid of pulseList) {
          state.pulsedIds.add(sid);
        }
        window.setTimeout(() => {
          for (const sid of pulseList) {
            state.pulsedIds.delete(sid);
          }
        }, 1600);
      }
      render();
    } catch (_err) {
      // Transient fetch failure; SSE reconnect or manual refresh will recover
    } finally {
      refreshInFlight = false;
      if (refreshQueued) {
        refreshQueued = false;
        const queuedIds = Array.from(pendingPulseIds);
        pendingPulseIds.clear();
        fetchBoardData(queuedIds);
      }
    }
  }

  async function handleLogout() {
    try {
      await fetch(
        "/api/spechatch/v1/projects/" + encodeURIComponent(state.slug) + "/board/logout",
        {
          method: "POST",
          credentials: "same-origin",
          headers: { "X-SpecHatch-Board": "1" },
        }
      );
    } finally {
      const root = document.getElementById("app");
      if (root) {
        while (root.firstChild) root.removeChild(root.firstChild);
        const box = el("div", "sh-empty");
        box.appendChild(el("h2", "", "Signed out"));
        box.appendChild(el("p", "", "Your Spec Board session has been revoked. Run 'spechatch board' to open a new session."));
        root.appendChild(box);
      }
    }
  }

  function startLocalPoll() {
    if (!state.localMode || state.localPollTimer !== null) return;
    const url =
      "/api/spechatch/v1/projects/" + encodeURIComponent(state.slug) + "/board/fingerprint";
    state.localPollTimer = window.setInterval(async () => {
      if (typeof document !== "undefined" && document.hidden) return;
      try {
        const resp = await fetch(url, { credentials: "same-origin" });
        if (!resp.ok) return;
        const payload = await resp.json();
        if (payload.fingerprint && payload.fingerprint !== state.localFingerprint) {
          state.localFingerprint = payload.fingerprint;
          fetchBoardData(null);
        }
      } catch (_err) {
        // Transient fetch failure; next poll will recover
      }
    }, 2000);
  }

  function connectSse() {
    if (state.localMode || typeof EventSource === "undefined") return;
    const url =
      "/api/spechatch/v1/projects/" + encodeURIComponent(state.slug) + "/events?replay=0";
    const es = new EventSource(url, { withCredentials: true });
    es.onopen = () => {
      state.sseState = "live";
      render();
    };
    es.onerror = () => {
      state.sseState = "reconnecting";
      render();
    };
    const refreshEvents = [
      "roadmap.upserted",
      "spec.created",
      "spec.updated",
      "spec.status_changed",
      "spec.approved",
      "spec.revised",
      "spec.claimed",
      "spec.released",
      "spec.tested",
      "spec.regressed",
      "tests.started",
      "tests.finished",
      "spec.needs_revalidation",
      "spec.stalled",
      "lesson.updated",
      "lesson.synced",
      "spec.recovered",
      "spec.abandoned",
      "spec.linked",
      "spec.unlinked",
      "version.bumped",
      "decision.created",
      "decision.updated",
      "decision.superseded",
      "decision.deprecated",
    ];
    for (const evName of refreshEvents) {
      es.addEventListener(evName, (msg) => {
        const sids = [];
        try {
          const parsed = JSON.parse(msg.data);
          if (parsed && parsed.spec_id) sids.push(parsed.spec_id);
          if (parsed && parsed.data && Array.isArray(parsed.data.spec_ids)) {
            for (const item of parsed.data.spec_ids) {
              if (item) sids.push(item);
            }
          }
        } catch (_e) {
          // Malformed SSE payload; still trigger coalesced refresh
        }
        scheduleBoardRefresh(sids);
      });
    }
  }

  window.addEventListener("keydown", (ev) => {
    if (ev.key === "Escape" && state.selectedId) {
      state.selectedId = null;
      render();
    } else if (ev.key === "/" && document.activeElement !== document.getElementById("sh-search")) {
      ev.preventDefault();
      const input = document.getElementById("sh-search");
      if (input) input.focus();
    }
  });

  state.slug = extractSlugFromPath();
  if (window.location.hash === "#view=graph") {
    state.view = "graph";
  }
  render();
  fetchBoardData(null).then(() => {
    if (state.localMode) {
      startLocalPoll();
    } else {
      connectSse();
    }
  });
})();
