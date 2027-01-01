import { lazy, Suspense, useEffect, useMemo, useState } from "react";

const MapView = lazy(() => import("./MapView"));

const API = import.meta.env.VITE_API_BASE_URL ?? "http://localhost:8000/api/v1";

interface Overview {
  constituency_count: number;
  verified_boundary_count: number;
  sc_count: number;
  st_count: number;
  general_count: number;
  state_count: number;
  union_territory_count: number;
  baseline_expected: number;
  baseline_status: string;
  states: Array<{ state_code: string; state_name: string; territory_type: string; constituency_count: number }>;
}

interface Constituency {
  id: string;
  state_code: string;
  state_name: string;
  official_name: string;
  constituency_number: number;
  reservation_category: "general" | "SC" | "ST";
  version_id: string;
  area_sq_km: number | null;
  source_url: string;
}

interface SourceInventory {
  retrievalDate: string;
  environmentNote: string;
  sources: Array<{ organization: string; title: string; originalUrl: string; verificationStatus: string; notes: string }>;
  gaps: string[];
}

interface BoundaryVersion {
  boundary_id: string;
  constituency_id: string;
  state_name: string;
  official_name: string;
  version_name: string;
  constituency_number: number;
  valid_from: string | null;
  event_title: string;
  event_status: "draft" | "final_notified" | "effective";
  effective_date: string | null;
}

type GeoCollection = GeoJSON.FeatureCollection<GeoJSON.MultiPolygon | GeoJSON.Polygon>;

interface ComparisonResult extends GeoCollection {
  comparison: {
    old_boundary_id: string;
    new_boundary_id: string;
    old_name: string;
    new_name: string;
    old_number: number;
    new_number: number;
    old_status: string;
    new_status: string;
    method: string;
  };
}

async function getJson<T>(url: string): Promise<T> {
  const response = await fetch(url);
  if (!response.ok) throw new Error(`API request failed (${response.status})`);
  return response.json() as Promise<T>;
}

export default function App() {
  const [overview, setOverview] = useState<Overview | null>(null);
  const [records, setRecords] = useState<Constituency[]>([]);
  const [boundaries, setBoundaries] = useState<GeoCollection | null>(null);
  const [sources, setSources] = useState<SourceInventory | null>(null);
  const [query, setQuery] = useState("");
  const [stateFilter, setStateFilter] = useState("");
  const [districtFilter, setDistrictFilter] = useState("");
  const [reservationFilter, setReservationFilter] = useState("");
  const [selected, setSelected] = useState<Constituency | null>(null);
  const [page, setPage] = useState(1);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [section, setSection] = useState<"overview" | "directory" | "comparison" | "sources">("overview");

  useEffect(() => {
    Promise.all([
      getJson<Overview>(`${API}/overview`),
      getJson<GeoCollection>(`${API}/boundaries`),
      getJson<SourceInventory>(`${API}/sources`),
    ])
      .then(([summary, shapes, inventory]) => {
        setOverview(summary);
        setBoundaries(shapes);
        setSources(inventory);
        setError("");
      })
      .catch((cause: unknown) => setError(cause instanceof Error ? cause.message : "Unable to load data"))
      .finally(() => setLoading(false));
  }, []);

  useEffect(() => {
    const params = new URLSearchParams({ page: String(page), page_size: "25" });
    if (query.trim()) params.set("q", query.trim());
    if (stateFilter) params.set("state", stateFilter);
    if (districtFilter.trim()) params.set("district", districtFilter.trim());
    if (reservationFilter) params.set("reservation", reservationFilter);
    getJson<{ items: Constituency[]; total: number }>(`${API}/constituencies?${params}`)
      .then((result) => {
        setRecords(result.items);
        setTotal(result.total);
      })
      .catch((cause: unknown) => setError(cause instanceof Error ? cause.message : "Unable to load directory"));
  }, [page, query, stateFilter, districtFilter, reservationFilter]);

  const loadedText = useMemo(() => {
    if (!overview) return "Loading";
    return `${overview.constituency_count.toLocaleString()} of ${overview.baseline_expected} expected`;
  }, [overview]);

  async function openConstituency(id: string) {
    try {
      const detail = await getJson<Constituency>(`${API}/constituencies/${id}`);
      setSelected(detail);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "Unable to load constituency");
    }
  }

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#" onClick={() => setSection("overview")}>
          <span className="brand-mark">CA</span>
          <span><strong>Constituency</strong><small>ATLAS · INDIA</small></span>
        </a>
        <div className="nav-label">EXPLORE</div>
        <button className={section === "overview" ? "nav-item active" : "nav-item"} onClick={() => setSection("overview")}>National overview</button>
        <button className={section === "directory" ? "nav-item active" : "nav-item"} onClick={() => setSection("directory")}>Constituency directory</button>
        <button className={section === "comparison" ? "nav-item active" : "nav-item"} onClick={() => setSection("comparison")}>Boundary comparison</button>
        <button className={section === "sources" ? "nav-item active" : "nav-item"} onClick={() => setSection("sources")}>Sources &amp; verification</button>
        <div className="sidebar-bottom">
          <span className="live-dot" />
          <div><strong>Data status</strong><small>{overview?.baseline_status === "reconciled" ? "Reconciled" : "Acquisition in progress"}</small></div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <div className="crumb">INDIA <span>/</span> {section === "overview" ? "NATIONAL OVERVIEW" : section === "directory" ? "DIRECTORY" : section === "comparison" ? "BOUNDARY COMPARISON" : "DATA SOURCES"}</div>
          <a className="top-link" href={`${API}/sources`} target="_blank" rel="noreferrer">Source registry <span>↗</span></a>
        </header>

        <div className="page">
          {error && <div className="alert" role="alert"><strong>Data service unavailable.</strong> {error}</div>}
          {section === "sources" ? (
            <SourcesPanel sources={sources} />
          ) : section === "comparison" ? (
            <ComparisonPanel />
          ) : (
            <>
              <section className="page-heading">
                <div>
                  <div className="eyebrow">PUBLIC DATA · SOURCE-TRACEABLE</div>
                  <h1>{section === "overview" ? "India’s parliamentary map" : "Constituency directory"}</h1>
                  <p>Explore verified Lok Sabha constituencies, their boundaries, and how they change over time.</p>
                </div>
                <span className="freshness">Inventory · {sources?.retrievalDate ?? "checking"}</span>
              </section>

              <div className="notice">
                <span className="notice-icon">i</span>
                <div><strong>Official records are being acquired and reconciled.</strong>
                  <p>The 543-seat figure is a validation target, not a loaded dataset. Unverified records and boundaries are intentionally not shown.</p>
                </div>
                <button onClick={() => setSection("sources")}>View source gaps <span>→</span></button>
              </div>

              <section className="metrics" aria-label="Dataset overview">
                <Metric label="VERIFIED RECORDS" value={overview?.constituency_count ?? "—"} detail={loadedText} />
                <Metric label="VERIFIED BOUNDARIES" value={overview?.verified_boundary_count ?? "—"} detail="Official GIS only" />
                <Metric label="SC RESERVED" value={overview?.sc_count ?? "—"} detail="Source reconciliation pending" />
                <Metric label="ST RESERVED" value={overview?.st_count ?? "—"} detail="Source reconciliation pending" />
              </section>

              <section className="map-card">
                <div className="card-header">
                  <div><h2>National constituency map</h2><p>{boundaries?.features.length ?? 0} verified boundary features</p></div>
                  <span className="version-pill">EFFECTIVE BOUNDARIES ONLY</span>
                </div>
                <div className="map-wrap">
                  {boundaries && boundaries.features.length > 0 ? (
                    <Suspense fallback={<div className="map-empty">Loading map renderer…</div>}>
                      <MapView data={boundaries} onSelect={openConstituency} />
                    </Suspense>
                  ) : (
                    <div className="map-empty">
                      <div className="map-empty-symbol">⌖</div>
                      <strong>No verified constituency polygons available</strong>
                      <p>Official GIS boundaries will appear here after their source, vintage, CRS, and geometry are validated.</p>
                    </div>
                  )}
                </div>
                <div className="map-footer"><span><i className="legend-dot general" /> General</span><span><i className="legend-dot sc" /> SC reserved</span><span><i className="legend-dot st" /> ST reserved</span><span className="map-footnote">Legend applies only to verified boundary data.</span></div>
              </section>

              <section className="directory-card">
                <div className="card-header directory-heading">
                  <div><h2>{section === "directory" ? "All constituencies" : "Verified constituency records"}</h2><p>{total.toLocaleString()} matching records · paginated</p></div>
                  <div className="exports">
                    <a href={`${API}/exports/constituencies.csv`}>↓ CSV</a>
                    <a href={`${API}/exports/boundaries.geojson`}>↓ GeoJSON</a>
                  </div>
                </div>
                <div className="filters">
                  <label className="search"><span>⌕</span><input aria-label="Search constituency" placeholder="Search name or number" value={query} onChange={(event) => { setPage(1); setQuery(event.target.value); }} /></label>
                  <select aria-label="Filter by state" value={stateFilter} onChange={(event) => { setPage(1); setStateFilter(event.target.value); }}>
                    <option value="">All states &amp; UTs</option>
                    {overview?.states.map((state) => <option key={state.state_code} value={state.state_code}>{state.state_name}</option>)}
                  </select>
                  <label className="district-search"><input aria-label="Filter by district" placeholder="District" value={districtFilter} onChange={(event) => { setPage(1); setDistrictFilter(event.target.value); }} /></label>
                  <select aria-label="Filter by reservation" value={reservationFilter} onChange={(event) => { setPage(1); setReservationFilter(event.target.value); }}>
                    <option value="">All reservation categories</option><option value="general">General</option><option value="SC">SC reserved</option><option value="ST">ST reserved</option>
                  </select>
                </div>
                <div className="table-scroll">
                  <table>
                    <thead><tr><th>CONSTITUENCY</th><th>STATE / UT</th><th>NO.</th><th>RESERVATION</th><th>AREA</th><th>SOURCE</th></tr></thead>
                    <tbody>
                      {records.map((record) => (
                        <tr key={record.id} onClick={() => openConstituency(record.id)} tabIndex={0} onKeyDown={(event) => event.key === "Enter" && openConstituency(record.id)}>
                          <td><strong>{record.official_name}</strong><small>{record.state_code}</small></td><td>{record.state_name}</td><td>{record.constituency_number}</td>
                          <td><span className={`badge ${record.reservation_category.toLowerCase()}`}>{record.reservation_category === "general" ? "General" : `${record.reservation_category} reserved`}</span></td>
                          <td>{record.area_sq_km ? `${record.area_sq_km.toLocaleString()} km²` : "—"}</td><td><a className="verified-label" href={record.source_url} target="_blank" rel="noreferrer" onClick={(event) => event.stopPropagation()}>Source ↗</a></td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                  {!loading && records.length === 0 && <div className="empty-table"><strong>No verified constituency records loaded.</strong><span>Check source acquisition status; no synthetic rows are displayed.</span></div>}
                </div>
                <div className="pagination"><span>Page {page} · {total} records</span><div><button disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button><button disabled={page * 25 >= total} onClick={() => setPage(page + 1)}>Next</button></div></div>
              </section>
            </>
          )}
        </div>
      </main>

      {selected && <div className="modal-backdrop" onClick={() => setSelected(null)}><section className="detail-panel" onClick={(event) => event.stopPropagation()}>
        <button className="close-button" aria-label="Close details" onClick={() => setSelected(null)}>×</button>
        <div className="eyebrow">VERIFIED CONSTITUENCY</div><h2>{selected.official_name}</h2>
        <p>{selected.state_name} · Constituency {selected.constituency_number}</p>
        <dl><dt>Reservation</dt><dd>{selected.reservation_category}</dd><dt>Boundary area</dt><dd>{selected.area_sq_km ? `${selected.area_sq_km.toLocaleString()} km²` : "Not available"}</dd></dl>
        <div className="detail-caveat">Only fields supported by the cited effective source are shown. Assembly segments and district associations appear when verified mappings are available.</div>
      </section></div>}
    </div>
  );
}

function Metric({ label, value, detail }: { label: string; value: number | string; detail: string }) {
  return <article className="metric-card"><span>{label}</span><strong>{typeof value === "number" ? value.toLocaleString() : value}</strong><small>{detail}</small></article>;
}

function SourcesPanel({ sources }: { sources: SourceInventory | null }) {
  if (!sources) return <section className="page-heading"><div><h1>Sources &amp; verification</h1><p>Loading the source registry…</p></div></section>;
  return <section className="sources-page">
    <div className="page-heading"><div><div className="eyebrow">PROVENANCE REGISTER</div><h1>Sources &amp; verification</h1><p>Every published record must link back to its original government source.</p></div><span className="freshness">Inventory · {sources.retrievalDate}</span></div>
    <div className="notice warning"><span className="notice-icon">!</span><div><strong>Acquisition blocked in this environment</strong><p>{sources.environmentNote}</p></div></div>
    <div className="source-list">{sources.sources.map((source) => <article className="source-row" key={source.title}>
      <div><span className="source-org">{source.organization}</span><h2>{source.title}</h2><a href={source.originalUrl} target="_blank" rel="noreferrer">{source.originalUrl} ↗</a><p>{source.notes}</p></div>
      <span className="status-unverified">{source.verificationStatus}</span>
    </article>)}</div>
    <article className="gap-card"><h2>Unresolved data gaps</h2><ul>{sources.gaps.map((gap) => <li key={gap}>{gap}</li>)}</ul></article>
  </section>;
}

function ComparisonPanel() {
  const [versions, setVersions] = useState<BoundaryVersion[]>([]);
  const [total, setTotal] = useState(0);
  const [page, setPage] = useState(1);
  const [oldId, setOldId] = useState("");
  const [newId, setNewId] = useState("");
  const [result, setResult] = useState<ComparisonResult | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");

  useEffect(() => {
    setLoading(true);
    getJson<{ items: BoundaryVersion[]; total: number }>(`${API}/boundary-versions?page=${page}&page_size=100`)
      .then((response) => {
        setVersions(response.items);
        setTotal(response.total);
        setError("");
      })
      .catch((cause: unknown) => setError(cause instanceof Error ? cause.message : "Unable to load versions"))
      .finally(() => setLoading(false));
  }, [page]);

  useEffect(() => {
    if (!oldId || !newId || oldId === newId) {
      setResult(null);
      return;
    }
    const params = new URLSearchParams({ old_boundary_id: oldId, new_boundary_id: newId });
    getJson<ComparisonResult>(`${API}/boundaries/compare?${params}`)
      .then((comparison) => {
        setResult(comparison);
        setError("");
      })
      .catch((cause: unknown) => {
        setResult(null);
        setError(cause instanceof Error ? cause.message : "Unable to compare boundaries");
      });
  }, [oldId, newId]);

  function optionLabel(version: BoundaryVersion) {
    const date = version.effective_date ?? version.valid_from ?? "date not recorded";
    return `${version.version_name} ${version.constituency_number} · ${version.state_name} · ${version.event_status} · ${date}`;
  }

  return (
    <section className="comparison-page">
      <div className="page-heading">
        <div><div className="eyebrow">VERSIONED GEOGRAPHY · POSTGIS OVERLAY</div><h1>Boundary comparison</h1><p>Compare two verified geographic versions without treating drafts as effective law.</p></div>
        <span className="freshness">{total.toLocaleString()} verified boundary versions</span>
      </div>
      <div className="notice">
        <span className="notice-icon">i</span>
        <div><strong>Legal status stays attached to each version.</strong><p>Draft, final-notified, and effective versions are distinct; geometry differences are derived from the selected source boundaries.</p></div>
      </div>
      <section className="compare-controls">
        <label>Earlier / reference version
          <select value={oldId} onChange={(event) => setOldId(event.target.value)}>
            <option value="">Select verified boundary</option>
            {versions.map((version) => <option key={version.boundary_id} value={version.boundary_id}>{optionLabel(version)}</option>)}
          </select>
        </label>
        <span className="compare-arrow">→</span>
        <label>Later / comparison version
          <select value={newId} onChange={(event) => setNewId(event.target.value)}>
            <option value="">Select verified boundary</option>
            {versions.map((version) => <option key={version.boundary_id} value={version.boundary_id}>{optionLabel(version)}</option>)}
          </select>
        </label>
        <div className="compare-pagination"><button disabled={page <= 1} onClick={() => setPage(page - 1)}>Previous</button><span>Page {page}</span><button disabled={page * 100 >= total} onClick={() => setPage(page + 1)}>Next</button></div>
      </section>
      {error && <div className="alert" role="alert">{error}</div>}
      {loading ? <div className="comparison-empty">Loading verified boundary versions…</div> : total === 0 ? (
        <div className="comparison-empty"><strong>No verified boundary versions are available.</strong><span>Comparison is disabled until official GIS geometries have verified source metadata.</span></div>
      ) : oldId === newId && oldId ? (
        <div className="comparison-empty">Choose two distinct boundary versions to compare.</div>
      ) : result ? (
        <>
          <div className="comparison-summary">
            <strong>{result.comparison.old_name} {result.comparison.old_number}</strong>
            <span className={`event-status ${result.comparison.old_status}`}>{result.comparison.old_status}</span>
            <span className="compare-arrow">→</span>
            <strong>{result.comparison.new_name} {result.comparison.new_number}</strong>
            <span className={`event-status ${result.comparison.new_status}`}>{result.comparison.new_status}</span>
          </div>
          <section className="map-card comparison-map-card">
            <div className="card-header"><div><h2>Boundary overlay and changed territory</h2><p>{result.features.length} comparison geometries</p></div><span className="version-pill">SOURCE GEOMETRIES VERIFIED</span></div>
            <div className="map-wrap">
              <Suspense fallback={<div className="map-empty">Loading map renderer…</div>}>
                <MapView data={result} onSelect={() => undefined} comparison />
              </Suspense>
            </div>
            <div className="map-footer"><span><i className="legend-dot old-boundary" /> Earlier</span><span><i className="legend-dot new-boundary" /> Later</span><span><i className="legend-dot added" /> Added</span><span><i className="legend-dot removed" /> Removed</span></div>
          </section>
          <p className="comparison-method">{result.comparison.method}</p>
        </>
      ) : (
        <div className="comparison-empty">{loading ? "Loading boundary versions…" : "Select two different verified boundary versions to calculate changes."}</div>
      )}
    </section>
  );
}
