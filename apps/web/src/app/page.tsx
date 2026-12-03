"use client";

import { ChangeEvent, DragEvent, useCallback, useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import { Button } from "@/components/ui/button";
import { EDAChart, type EDAChartData } from "@/components/eda-chart";
import { createClient, isSupabaseConfigured } from "@/lib/supabase/client";

type ColumnProfile = {
  name: string;
  inferred_type: "number" | "boolean" | "datetime" | "categorical" | "text" | "empty";
  null_count: number;
  null_percent: number;
  unique_count: number;
  sample_values: (string | number | boolean | null)[];
  likely_identifier: boolean;
  constant: boolean;
};
type Profile = { row_count: number; column_count: number; duplicate_rows: number; columns: ColumnProfile[] };
type Inspection = {
  dataset_id: string; filename: string; format: string; profile: Profile;
  preview: Record<string, unknown>[]; expires_in_seconds: number;
};
type CleaningPreview = {
  before: Profile; after: Profile; removed_duplicate_rows: number; removed_empty_rows: number;
  trimmed_cells: number; preview: Record<string, unknown>[];
};
type NumericSummary = { field: string; count: number; mean: number; median: number; minimum: number; maximum: number; outlier_count: number };
type CategorySummary = { field: string; top_values: { value: string; count: number; percent: number }[] };
type EDAFinding = { evidence_id: string; kind: string; title: string; explanation: string; severity: string };
type EDAResult = {
  dataset_id: string; profile: Profile; numeric_summaries: NumericSummary[];
  categorical_summaries: CategorySummary[]; date_ranges: { field: string; valid_count: number; start: string; end: string }[];
  associations: { left_field: string; right_field: string; spearman_rho: number; complete_rows: number }[];
  charts: EDAChartData[]; findings: EDAFinding[];
};
type MLTask = "classification" | "regression" | "clustering" | "anomaly" | "forecast";
type MLResult = { status: "complete" | "unsupported"; task: MLTask; summary: string; rationale: string[]; metrics: Record<string, number>; baseline_metrics: Record<string, number>; selected_model: string | null; row_count: number; feature_count: number; details: Record<string, unknown> };
type InsightResult = { provider: "offline" | "ollama" | "gemini"; status: "complete" | "fallback"; summary: string; claims: { evidence_ids: string[]; observation: string; recommendation: string }[]; evidence: { id: string; fact: string }[]; notice?: string | null };
type SavedDataset = { id: string; name: string; storage_path: string; format: string; size_bytes: number; created_at: string };
type HistoryItem = { id: string; analysis_type: string; created_at: string; config_json: Record<string, unknown>; result_json: Record<string, unknown> };
type CleaningOptions = { drop_duplicate_rows: boolean; drop_empty_rows: boolean; trim_strings: boolean };

const API_URL = process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000";
const TYPE_LABEL: Record<ColumnProfile["inferred_type"], string> = {
  number: "Number", boolean: "Boolean", datetime: "Date / time",
  categorical: "Category", text: "Text", empty: "Empty",
};

function formatNumber(value: number) {
  return new Intl.NumberFormat("en-US").format(value);
}
function formatCell(value: unknown) {
  if (value === null || value === undefined || value === "") return "—";
  if (typeof value === "object") return JSON.stringify(value);
  return String(value);
}
function fileSize(bytes: number) {
  return bytes < 1024 * 1024 ? `${(bytes / 1024).toFixed(0)} KB` : `${(bytes / 1024 / 1024).toFixed(1)} MB`;
}
function getErrorMessage(error: unknown) {
  if (error instanceof Error) return error.message;
  return "Something went wrong. Please try again.";
}

async function readApiError(response: Response) {
  try {
    const body = await response.json();
    const detail = body?.detail;
    return typeof detail === "string" ? detail : detail?.message || "The request could not be completed.";
  } catch {
    return "The API could not be reached. Check that the DataInsight API is running.";
  }
}

async function dataApiFetch(input: RequestInfo | URL, init: RequestInit = {}) {
  const headers = new Headers(init.headers);
  if (isSupabaseConfigured()) {
    const { data } = await createClient().auth.getSession();
    if (!data.session) throw new Error("Your sign-in expired. Sign in again to continue.");
    headers.set("Authorization", `Bearer ${data.session.access_token}`);
  }
  return fetch(input, { ...init, headers });
}

export default function Home() {
  const router = useRouter();
  const inputRef = useRef<HTMLInputElement>(null);
  const [inspection, setInspection] = useState<Inspection | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [isDragging, setIsDragging] = useState(false);
  const [isUploading, setIsUploading] = useState(false);
  const [isPreviewing, setIsPreviewing] = useState(false);
  const [isApplying, setIsApplying] = useState(false);
  const [error, setError] = useState("");
  const [options, setOptions] = useState<CleaningOptions>({
    drop_duplicate_rows: false, drop_empty_rows: false, trim_strings: false,
  });
  const [cleaning, setCleaning] = useState<CleaningPreview | null>(null);
  const [eda, setEda] = useState<EDAResult | null>(null);
  const [isAnalyzing, setIsAnalyzing] = useState(false);
  const [mlTask, setMlTask] = useState<MLTask>("classification");
  const [mlTarget, setMlTarget] = useState("");
  const [dateColumn, setDateColumn] = useState("");
  const [mlResult, setMlResult] = useState<MLResult | null>(null);
  const [isModeling, setIsModeling] = useState(false);
  const [insightProvider, setInsightProvider] = useState<"offline" | "ollama" | "gemini">("offline");
  const [externalConsent, setExternalConsent] = useState(false);
  const [insightSource, setInsightSource] = useState<"eda" | "ml">("eda");
  const [insights, setInsights] = useState<InsightResult | null>(null);
  const [isExplaining, setIsExplaining] = useState(false);
  const [authReady, setAuthReady] = useState(() => !isSupabaseConfigured());
  const [userEmail, setUserEmail] = useState("");
  const [userId, setUserId] = useState("");
  const [workspaceId, setWorkspaceId] = useState("");
  const [savedStoragePath, setSavedStoragePath] = useState("");
  const [saveNotice, setSaveNotice] = useState("");
  const [analysisHistory, setAnalysisHistory] = useState<HistoryItem[]>([]);
  const [savedDatasets, setSavedDatasets] = useState<SavedDataset[]>([]);

  useEffect(() => {
    if (!isSupabaseConfigured()) return;
    const supabase = createClient();
    let active = true;
    async function loadAccount() {
      const { data, error } = await supabase.auth.getUser();
      if (!active) return;
      if (error || !data.user) { router.replace("/login"); return; }
      setUserId(data.user.id); setUserEmail(data.user.email || "");
      const { data: project, error: projectError } = await supabase.from("projects").select("id").order("created_at", { ascending: true }).limit(1).maybeSingle();
      if (projectError) { setSaveNotice("Workspace could not be loaded. Check that the Supabase migrations are applied."); setAuthReady(true); return; }
      let selected = project;
      if (!selected) {
        const created = await supabase.from("projects").insert({ name: "My workspace" }).select("id").single();
        if (created.error) { setSaveNotice("Your account is ready, but workspace setup could not complete."); setAuthReady(true); return; }
        selected = created.data;
      }
      setWorkspaceId(selected.id);
      const [{ data: history }, { data: datasets }] = await Promise.all([
        supabase.from("analysis_runs").select("id,analysis_type,created_at,config_json,result_json").eq("project_id", selected.id).order("created_at", { ascending: false }).limit(10),
        supabase.from("datasets").select("id,name,storage_path,format,size_bytes,created_at").eq("project_id", selected.id).order("created_at", { ascending: false }).limit(20),
      ]);
      if (active && history) setAnalysisHistory(history as typeof analysisHistory);
      if (active && datasets) setSavedDatasets(datasets as SavedDataset[]);
      if (active) setAuthReady(true);
    }
    void loadAccount();
    const { data: listener } = supabase.auth.onAuthStateChange((event, session) => {
      if (event === "SIGNED_OUT" || !session) router.replace("/login");
      else { setUserId(session.user.id); setUserEmail(session.user.email || ""); }
    });
    return () => { active = false; listener.subscription.unsubscribe(); };
  }, [router]);

  const persistDataset = useCallback(async (selectedFile: File, dataset: Inspection) => {
    if (!isSupabaseConfigured() || !userId) return;
    const supabase = createClient();
    let projectId = workspaceId;
    if (!projectId) {
      const { data, error } = await supabase.from("projects").insert({ name: "My workspace" }).select("id").single();
      if (error) throw error;
      projectId = data.id; setWorkspaceId(projectId);
    }
    const safeFilename = selectedFile.name.replace(/[^a-zA-Z0-9._-]/g, "_").slice(-160);
    const storagePath = `${userId}/${projectId}/${dataset.dataset_id}/${safeFilename}`;
    const { error: uploadError } = await supabase.storage.from("business-datasets").upload(storagePath, selectedFile, { contentType: selectedFile.type || "application/octet-stream", upsert: false });
    if (uploadError) throw uploadError;
    const profile = { ...dataset.profile, columns: dataset.profile.columns.map((column) => ({ name: column.name, inferred_type: column.inferred_type, null_count: column.null_count, null_percent: column.null_percent, unique_count: column.unique_count, likely_identifier: column.likely_identifier, constant: column.constant })) };
    const { error: insertError } = await supabase.from("datasets").insert({ id: dataset.dataset_id, project_id: projectId, name: dataset.filename, storage_path: storagePath, format: dataset.format, size_bytes: selectedFile.size, row_count: dataset.profile.row_count, column_count: dataset.profile.column_count, profile_json: profile });
    if (insertError) { await supabase.storage.from("business-datasets").remove([storagePath]); throw insertError; }
    setSavedStoragePath(storagePath); setSaveNotice("Saved to your private workspace.");
    const { data: saved } = await supabase.from("datasets").select("id,name,storage_path,format,size_bytes,created_at").eq("id", dataset.dataset_id).single();
    if (saved) setSavedDatasets((current) => [saved as SavedDataset, ...current.filter((item) => item.id !== saved.id)].slice(0, 20));
  }, [userId, workspaceId]);

  async function persistAnalysis(analysisType: "eda" | "ml" | "insights", config: Record<string, unknown>, result: unknown) {
    if (!isSupabaseConfigured() || !workspaceId || !inspection || !savedStoragePath) return;
    const supabase = createClient();
    const resultJson = JSON.parse(JSON.stringify(result)) as Record<string, unknown>;
    const profile = resultJson.profile as { columns?: Record<string, unknown>[] } | undefined;
    if (profile?.columns) profile.columns = profile.columns.map((column) => Object.fromEntries(Object.entries(column).filter(([key]) => key !== "sample_values")));
    const { error } = await supabase.from("analysis_runs").insert({ project_id: workspaceId, dataset_id: inspection.dataset_id, analysis_type: analysisType, config_json: { ...config, dataset_id: inspection.dataset_id, dataset_name: inspection.filename }, result_json: resultJson });
    if (error) { setSaveNotice("Analysis finished, but could not be saved to history."); return; }
    setSaveNotice("Analysis saved to your workspace history.");
    const { data } = await supabase.from("analysis_runs").select("id,analysis_type,created_at,config_json,result_json").eq("project_id", workspaceId).order("created_at", { ascending: false }).limit(10);
    if (data) setAnalysisHistory(data as typeof analysisHistory);
  }

  async function deleteSavedDataset() {
    if (!inspection || !savedStoragePath) return;
    const saved = savedDatasets.find((item) => item.id === inspection.dataset_id);
    if (saved) await deleteSavedRecord(saved);
  }

  async function deleteSavedRecord(dataset: SavedDataset) {
    if (!window.confirm(`Delete ${dataset.name} and its saved analysis history? This cannot be undone.`)) return;
    const supabase = createClient();
    const { error: storageError } = await supabase.storage.from("business-datasets").remove([dataset.storage_path]);
    if (storageError) { setSaveNotice("The private file could not be deleted. Please retry."); return; }
    const { error } = await supabase.from("datasets").delete().eq("id", dataset.id);
    if (error) { setSaveNotice("File removed, but its database record could not be deleted."); return; }
    if (inspection?.dataset_id === dataset.id) setSavedStoragePath("");
    setSavedDatasets((current) => current.filter((item) => item.id !== dataset.id)); setAnalysisHistory((current) => current.filter((item) => item.config_json.dataset_id !== dataset.id)); setSaveNotice("Saved dataset and its analysis history deleted.");
  }

  async function signOut() {
    if (!isSupabaseConfigured()) return;
    await createClient().auth.signOut();
    router.replace("/login");
  }

  async function downloadSavedDataset(dataset: SavedDataset) {
    const { data, error } = await createClient().storage.from("business-datasets").createSignedUrl(dataset.storage_path, 60);
    if (error || !data?.signedUrl) { setSaveNotice("Could not create a private download link. Please retry."); return; }
    window.location.assign(data.signedUrl);
  }

  function downloadAnalysisReport(item: HistoryItem) {
    const report = { product: "DataInsight", created_at: item.created_at, analysis_type: item.analysis_type, configuration: item.config_json, computed_result: item.result_json };
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: "application/json" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `datainsight-${item.analysis_type}-${new Date(item.created_at).toISOString().slice(0, 10)}.json`;
    anchor.click();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const inspectFile = useCallback(async (selected: File) => {
    setError(""); setCleaning(null); setEda(null); setMlResult(null); setInspection(null); setFile(selected); setIsUploading(true);
    try {
      const body = new FormData(); body.append("file", selected);
      const response = await dataApiFetch(`${API_URL}/api/v1/datasets/inspect`, { method: "POST", body });
      if (!response.ok) throw new Error(await readApiError(response));
      const inspected: Inspection = await response.json();
      setInspection(inspected);
      try { await persistDataset(selected, inspected); }
      catch { setSaveNotice("Upload analyzed in this session, but could not be saved to your private workspace."); }
    } catch (reason) {
      setError(getErrorMessage(reason));
    } finally { setIsUploading(false); }
  }, [persistDataset]);

  function onFileChange(event: ChangeEvent<HTMLInputElement>) {
    const selected = event.target.files?.[0];
    if (selected) void inspectFile(selected);
    event.target.value = "";
  }
  function onDrop(event: DragEvent<HTMLDivElement>) {
    event.preventDefault(); setIsDragging(false);
    const selected = event.dataTransfer.files?.[0];
    if (selected) void inspectFile(selected);
  }
  async function previewCleaning() {
    if (!inspection) return;
    setIsPreviewing(true); setError("");
    try {
      const response = await dataApiFetch(`${API_URL}/api/v1/datasets/${inspection.dataset_id}/cleaning-preview`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(options),
      });
      if (!response.ok) throw new Error(await readApiError(response));
      setCleaning(await response.json());
    } catch (reason) { setError(getErrorMessage(reason)); }
    finally { setIsPreviewing(false); }
  }
  async function applyCleaning() {
    if (!inspection || !cleaning) return;
    setIsApplying(true); setError("");
    try {
      const response = await dataApiFetch(`${API_URL}/api/v1/datasets/${inspection.dataset_id}/clean`, {
        method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(options),
      });
      if (!response.ok) throw new Error(await readApiError(response));
      setInspection(await response.json()); setCleaning(null); setEda(null);
    } catch (reason) { setError(getErrorMessage(reason)); }
    finally { setIsApplying(false); }
  }
  async function runEda() {
    if (!inspection) return;
    setIsAnalyzing(true); setError(""); setEda(null);
    try {
      const response = await dataApiFetch(`${API_URL}/api/v1/analyses/eda`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ dataset_id: inspection.dataset_id }),
      });
      if (!response.ok) throw new Error(await readApiError(response));
      const result: EDAResult = await response.json();
      setEda(result);
      await persistAnalysis("eda", {}, result);
    } catch (reason) { setError(getErrorMessage(reason)); }
    finally { setIsAnalyzing(false); }
  }
  async function runModel() {
    if (!inspection) return;
    setIsModeling(true); setError(""); setMlResult(null);
    try {
      const response = await dataApiFetch(`${API_URL}/api/v1/analyses/ml`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ dataset_id: inspection.dataset_id, task: mlTask, target: mlTarget || undefined, date_column: dateColumn || undefined }),
      });
      if (!response.ok) throw new Error(await readApiError(response));
      const result: MLResult = await response.json();
      setMlResult(result);
      await persistAnalysis("ml", { task: mlTask, target: mlTarget, date_column: dateColumn }, result);
    } catch (reason) { setError(getErrorMessage(reason)); }
    finally { setIsModeling(false); }
  }
  async function runExplanation() {
    if (!inspection) return;
    setIsExplaining(true); setError(""); setInsights(null);
    try {
      const response = await dataApiFetch(`${API_URL}/api/v1/analyses/explain`, {
        method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ dataset_id: inspection.dataset_id, analysis: insightSource, task: insightSource === "ml" ? mlTask : undefined, target: insightSource === "ml" ? mlTarget || undefined : undefined, date_column: insightSource === "ml" ? dateColumn || undefined : undefined, provider: insightProvider, external_data_consent: insightProvider === "gemini" && externalConsent }),
      });
      if (!response.ok) throw new Error(await readApiError(response));
      const result: InsightResult = await response.json();
      setInsights(result);
      await persistAnalysis("insights", { analysis: insightSource, provider: insightProvider, task: mlTask, target: mlTarget }, result);
    } catch (reason) { setError(getErrorMessage(reason)); }
    finally { setIsExplaining(false); }
  }
  function toggleOption(key: keyof CleaningOptions) {
    setOptions((current) => ({ ...current, [key]: !current[key] }));
    setCleaning(null);
  }

  if (isSupabaseConfigured() && !authReady) return <main className="auth-shell"><section className="auth-card"><span className="loader" /><p>Loading your private workspace…</p></section></main>;

  return (
    <div className="app-shell">
      <aside className="sidebar">
        <a className="brand" href="#top" aria-label="DataInsight home">
          <span className="brand-mark"><svg viewBox="0 0 32 32" aria-hidden="true"><path d="M5 21.5 12.2 14l5.2 4.5L27 8"/><path d="M20.5 8H27v6.5"/><circle cx="5" cy="21.5" r="1.8"/><circle cx="12.2" cy="14" r="1.8"/><circle cx="17.4" cy="18.5" r="1.8"/></svg></span>
          <span className="brand-copy"><strong>DataInsight</strong><small>BUSINESS INTELLIGENCE</small></span>
        </a>
        <div className="workspace-label">WORKSPACE</div>
        <button className="workspace-switch" type="button"><span className="workspace-avatar">M</span><span className="workspace-text"><strong>My workspace</strong><small>Personal</small></span><span className="chevron">⌄</span></button>
        <div className="nav-caption">GET STARTED</div>
        <nav className="side-nav" aria-label="Main navigation">
          <a href="#upload" className="nav-item active"><span className="nav-icon">▧</span>Data workspace</a>
          <a href="#profile" className="nav-item"><span className="nav-icon">◫</span>Dataset profile</a>
        </nav>
        <div className="sidebar-spacer" />
        <div className="privacy-note"><span className="privacy-icon">◈</span><div><strong>Your data stays yours</strong><p>{isSupabaseConfigured() ? "Private storage and saved history protected by your account." : "Uploads are processed temporarily and expire after 30 minutes."}</p></div></div>
        <div className="sidebar-footer"><span className="status-dot" />{isSupabaseConfigured() ? "Private workspace" : "Local workspace"} <span className="version">MVP · 0.1</span></div>
      </aside>

      <main className="main-content" id="top">
        <header className="topbar">
          <div className="breadcrumbs"><span>Workspace</span><span className="crumb-sep">/</span><strong>Data onboarding</strong></div>
          <div className="topbar-right"><span className="local-badge"><span className="status-dot" />{isSupabaseConfigured() ? "Private workspace" : "Local processing"}</span>{userEmail ? <><span className="account-email">{userEmail}</span><button className="auth-signout" type="button" onClick={() => void signOut()}>Sign out</button></> : <span className="avatar">M</span>}</div>
        </header>

        <div className="page-content" id="upload">
          {saveNotice && <div className="save-notice" role="status">{saveNotice}</div>}
          <div className="eyebrow"><span className="eyebrow-line" />YOUR BUSINESS, IN FOCUS</div>
          <div className="page-heading-row">
            <div><h1>Bring your data into focus.</h1><p className="page-subtitle">Start with a dataset. We’ll help you understand what’s inside.</p></div>
            <div className="step-indicator"><span className="step-number">01</span><span><strong>Data onboarding</strong><small>Step 1 of 4</small></span><span className="step-track"><i /></span></div>
          </div>

          {!inspection && !isUploading && <section className={`upload-card ${isDragging ? "drag-active" : ""}`} onDragOver={(event) => { event.preventDefault(); setIsDragging(true); }} onDragLeave={() => setIsDragging(false)} onDrop={onDrop} aria-label="Upload dataset">
            <div className="upload-orbit"><div className="upload-icon"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M12 16V4m0 0L7.5 8.5M12 4l4.5 4.5M5 14.5v4A1.5 1.5 0 0 0 6.5 20h11a1.5 1.5 0 0 0 1.5-1.5v-4"/></svg></div></div>
            <h2>Upload your business data</h2><p className="upload-copy">Drop a file here, or <Button variant="ghost" className="text-button" onClick={() => inputRef.current?.click()}>browse files</Button></p>
            <div className="format-row"><span>CSV</span><span>XLSX</span><span>XLS</span><span>JSON</span><i />Up to 20 MB</div>
            <input ref={inputRef} className="sr-only" type="file" accept=".csv,.xlsx,.xls,.json,text/csv,application/json,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet,application/vnd.ms-excel" onChange={onFileChange} aria-label="Choose a dataset file" />
            <div className="upload-divider"><span>WHAT HAPPENS NEXT</span></div>
            <div className="process-steps"><div><span className="process-index">1</span><span><strong>We inspect</strong><small>Understand the shape</small></span></div><span className="process-arrow">→</span><div><span className="process-index">2</span><span><strong>You review</strong><small>Preview before changes</small></span></div><span className="process-arrow">→</span><div><span className="process-index">3</span><span><strong>Get clarity</strong><small>Explore your data</small></span></div></div>
          </section>}

          {isUploading && <section className="loading-card"><span className="loader" /><div><strong>Inspecting your dataset…</strong><p>{file?.name} · {file ? fileSize(file.size) : ""}</p></div></section>}
          {error && <div className="error-banner" role="alert"><span>!</span><div><strong>We couldn’t process this dataset</strong><p>{error}</p></div><button type="button" onClick={() => setError("")} aria-label="Dismiss error">×</button></div>}

          {inspection && <>
            <section className="dataset-banner"><div className="file-symbol"><span>{inspection.format.toUpperCase() === "XLSX" ? "X" : inspection.format.toUpperCase() === "JSON" ? "{}" : "▤"}</span></div><div className="dataset-title"><span className="section-kicker">DATASET READY TO EXPLORE</span><h2>{inspection.filename}</h2><p>Uploaded just now <span>·</span> {savedStoragePath ? "private workspace copy saved" : "temporary workspace"} <span>·</span> expires in {Math.ceil(inspection.expires_in_seconds / 60)} min</p></div><div className="dataset-actions"><Button className="primary-button analyze-button" disabled={isAnalyzing} onClick={() => void runEda()}>{isAnalyzing ? <><span className="button-spinner" />Analyzing</> : "Explore insights"}<span>→</span></Button><Button variant="outline" className="secondary-button replace-button" onClick={() => inputRef.current?.click()}>Replace file</Button>{savedStoragePath && <Button variant="outline" className="secondary-button replace-button" onClick={() => void deleteSavedDataset()}>Delete saved copy</Button>}</div><input ref={inputRef} className="sr-only" type="file" accept=".csv,.xlsx,.xls,.json" onChange={onFileChange} aria-label="Replace dataset file" /></section>
            <section className="metric-grid" id="profile" aria-label="Dataset summary">
              <Metric label="ROWS" value={formatNumber(inspection.profile.row_count)} note="records detected" icon="↕" />
              <Metric label="COLUMNS" value={formatNumber(inspection.profile.column_count)} note="fields detected" icon="▥" />
              <Metric label="DUPLICATES" value={formatNumber(inspection.profile.duplicate_rows)} note="identical rows" icon="⧉" accent={inspection.profile.duplicate_rows > 0 ? "amber" : "green"} />
              <Metric label="MISSING CELLS" value={formatNumber(inspection.profile.columns.reduce((total, column) => total + column.null_count, 0))} note="across all fields" icon="◌" accent="blue" />
            </section>

            <div className="section-heading"><div><span className="section-kicker">SCHEMA & QUALITY</span><h2>Here’s what we found</h2></div><span className="quality-pill"><span className="status-dot" />Profile complete</span></div>
            <section className="columns-card">
              <div className="table-scroll"><table><thead><tr><th>FIELD</th><th>TYPE</th><th>FILLED</th><th>UNIQUE</th><th>OBSERVATIONS</th><th>SAMPLE VALUES</th></tr></thead><tbody>
                {inspection.profile.columns.map((column) => <tr key={column.name}>
                  <td className="field-name"><span className={`field-glyph ${column.inferred_type}`}>{column.inferred_type === "number" ? "#" : column.inferred_type === "datetime" ? "◷" : column.inferred_type === "boolean" ? "◉" : "Aa"}</span><strong>{column.name}</strong></td>
                  <td><span className={`type-pill type-${column.inferred_type}`}>{TYPE_LABEL[column.inferred_type]}</span></td>
                  <td><div className="filled-cell"><div className="tiny-track"><i style={{ width: `${100 - column.null_percent}%` }} /></div><span>{(100 - column.null_percent).toFixed(column.null_percent % 1 ? 1 : 0)}%</span></div></td>
                  <td className="muted-cell">{formatNumber(column.unique_count)}</td>
                  <td>{column.likely_identifier && <span className="observation-pill">Likely ID</span>}{column.constant && <span className="observation-pill amber-pill">Constant</span>}{column.null_percent > 0 && <span className="observation-pill amber-pill">{column.null_percent}% missing</span>}{!column.likely_identifier && !column.constant && column.null_percent === 0 && <span className="clean-label"><span>✓</span> No issues</span>}</td>
                  <td className="samples">{column.sample_values.length ? column.sample_values.map((value, index) => <span className="sample-chip" key={`${column.name}-${index}`}>{formatCell(value)}</span>) : <span className="muted-cell">No values</span>}</td>
                </tr>)}
              </tbody></table></div>
              <div className="table-footnote"><span>Type detection is an initial estimate. You can verify fields in the preview below.</span><span>{inspection.profile.column_count} fields</span></div>
            </section>

            <section className="cleaning-section">
              <div className="cleaning-intro"><span className="section-kicker">OPTIONAL CLEANUP</span><h2>Choose what to tidy</h2><p>Preview the impact first. We won’t change your dataset until you apply these options.</p></div>
              <div className="cleaning-card">
                <OptionRow checked={options.drop_duplicate_rows} onClick={() => toggleOption("drop_duplicate_rows")} title="Remove duplicate rows" description={`${formatNumber(inspection.profile.duplicate_rows)} identical rows detected`} />
                <OptionRow checked={options.drop_empty_rows} onClick={() => toggleOption("drop_empty_rows")} title="Remove completely empty rows" description="Rows with no values in any field" />
                <OptionRow checked={options.trim_strings} onClick={() => toggleOption("trim_strings")} title="Trim extra spaces in text" description="Clean leading and trailing whitespace" />
                <div className="cleaning-actions"><Button variant="outline" className="secondary-button" disabled={isPreviewing || !Object.values(options).some(Boolean)} onClick={() => void previewCleaning()}>{isPreviewing ? <><span className="button-spinner" />Preparing preview</> : "Preview changes"}</Button>{cleaning && <Button className="primary-button small-primary" disabled={isApplying} onClick={() => void applyCleaning()}>{isApplying ? "Applying…" : "Apply cleanup"}<span>→</span></Button>}</div>
                {cleaning && <div className="preview-result" aria-live="polite"><strong>Previewed impact</strong><span>{formatNumber(cleaning.removed_duplicate_rows)} duplicates · {formatNumber(cleaning.removed_empty_rows)} empty rows · {formatNumber(cleaning.trimmed_cells)} cells trimmed</span><span>{formatNumber(cleaning.before.row_count)} → {formatNumber(cleaning.after.row_count)} rows</span></div>}
              </div>
            </section>

            {isAnalyzing && <section className="loading-card eda-loading"><span className="loader" /><div><strong>Finding patterns in your data…</strong><p>Calculating summaries and relationships from the uploaded records.</p></div></section>}
            {eda && <EdaDashboard result={eda} />}
            <section className="model-planner" aria-labelledby="model-title">
              <div className="eda-heading"><div><span className="section-kicker">PREDICTIVE ANALYSIS</span><h2 id="model-title">Choose a question to model</h2><p>We’ll select and compare suitable methods using your data. Model scores are evaluations, not guarantees.</p></div><span className="computed-badge">Local computation · seed 42</span></div>
              <div className="planner-controls">
                <label>Analysis type<select value={mlTask} onChange={(event) => { setMlTask(event.target.value as MLTask); setMlResult(null); }}><option value="classification">Classification</option><option value="regression">Regression</option><option value="clustering">Customer or product groups</option><option value="anomaly">Unusual records</option><option value="forecast">Time series forecast</option></select></label>
                {(mlTask === "classification" || mlTask === "regression" || mlTask === "forecast") && <label>{mlTask === "forecast" ? "Value to forecast" : "What should be predicted?"}<select value={mlTarget} onChange={(event) => setMlTarget(event.target.value)}><option value="">Choose a field</option>{inspection.profile.columns.filter((column) => mlTask === "classification" ? column.inferred_type === "categorical" || column.inferred_type === "boolean" || column.inferred_type === "number" : column.inferred_type === "number").map((column) => <option key={column.name} value={column.name}>{column.name}</option>)}</select></label>}
                {mlTask === "forecast" && <label>Date field<select value={dateColumn} onChange={(event) => setDateColumn(event.target.value)}><option value="">Choose a field</option>{inspection.profile.columns.filter((column) => column.inferred_type === "datetime").map((column) => <option key={column.name} value={column.name}>{column.name}</option>)}</select></label>}
                <Button className="primary-button" disabled={isModeling || ((mlTask === "classification" || mlTask === "regression" || mlTask === "forecast") && !mlTarget) || (mlTask === "forecast" && !dateColumn)} onClick={() => void runModel()}>{isModeling ? "Comparing models…" : "Run analysis"}<span>→</span></Button>
              </div>
              {mlResult && <div className={`model-result ${mlResult.status}`} aria-live="polite"><div><strong>{mlResult.selected_model || "Analysis planner"}</strong><p>{mlResult.summary}</p></div>{mlResult.status === "complete" && <><div className="model-metrics">{Object.entries(mlResult.metrics).map(([key, value]) => <span key={key}><small>{key.replaceAll("_", " ")}</small><strong>{Number(value).toLocaleString(undefined,{maximumFractionDigits:3})}</strong></span>)}</div><details><summary>How this was selected</summary><ul>{mlResult.rationale.map((item) => <li key={item}>{item}</li>)}</ul>{mlResult.baseline_metrics && <p>Baseline scores: {Object.entries(mlResult.baseline_metrics).map(([key,value]) => `${key.replaceAll("_"," ")} ${Number(value).toFixed(3)}`).join(" · ")}</p>}{Array.isArray(mlResult.details.permutation_importance) && <div className="importance-list"><strong>Feature importance · permutation score change</strong>{(mlResult.details.permutation_importance as {field:string;score_change:number}[]).map((item) => <span key={item.field}>{item.field}<b>{item.score_change.toFixed(3)}</b></span>)}<small>Changing a field’s values affected this model score by the amount shown. This is not causal evidence.</small></div>}{Array.isArray(mlResult.details.forecast) && <div className="forecast-list">{(mlResult.details.forecast as {date:string;value:number}[]).map((point) => <span key={point.date}>{new Date(point.date).toLocaleDateString()}: {point.value.toLocaleString(undefined,{maximumFractionDigits:2})}</span>)}</div>}</details></>}</div>}
            </section>
            <section className="model-planner insight-planner" aria-labelledby="insight-title">
              <div className="eda-heading"><div><span className="section-kicker">EVIDENCE-BASED EXPLANATION</span><h2 id="insight-title">Turn results into next steps</h2><p>Insights are based on recomputed statistics and model results. No raw rows are sent to AI providers.</p></div><span className="computed-badge">Offline by default</span></div>
              <div className="planner-controls">
                <label>Evidence source<select value={insightSource} onChange={(event) => setInsightSource(event.target.value as "eda" | "ml")}><option value="eda">Exploratory analysis</option><option value="ml">Predictive analysis</option></select></label>
                <label>Explanation provider<select value={insightProvider} onChange={(event) => setInsightProvider(event.target.value as "offline" | "ollama" | "gemini")}><option value="offline">Local deterministic summary</option><option value="ollama">Local Ollama</option><option value="gemini">Gemini API</option></select></label>
                {insightProvider === "gemini" && <label className="consent-row"><input type="checkbox" checked={externalConsent} onChange={(event) => setExternalConsent(event.target.checked)} />I consent to send aggregate analysis evidence to Google Gemini for this request.</label>}
                <Button className="primary-button" disabled={isExplaining || (insightProvider === "gemini" && !externalConsent) || (insightSource === "ml" && ["classification", "regression", "forecast"].includes(mlTask) && !mlTarget) || (insightSource === "ml" && mlTask === "forecast" && !dateColumn)} onClick={() => void runExplanation()}>{isExplaining ? "Preparing explanation…" : "Generate explanation"}<span>→</span></Button>
              </div>
              {insights && <div className={`insight-result ${insights.status}`} aria-live="polite"><strong>{insights.summary}</strong>{insights.notice && <p>{insights.notice}</p>}<div className="insight-cards">{insights.claims.map((claim, index) => <article key={`${claim.evidence_ids.join("-")}-${index}`}><span>{claim.evidence_ids.join(", ")}</span><p>{claim.observation}</p><small>Suggested next step</small><p>{claim.recommendation}</p></article>)}</div>{insights.evidence.length > 0 && <details><summary>View computed evidence ({insights.evidence.length})</summary><ul>{insights.evidence.map((item) => <li key={item.id}><b>{item.id}</b> {item.fact}</li>)}</ul></details>}</div>}
            </section>

            <section className="preview-section"><div className="section-heading"><div><span className="section-kicker">A QUICK LOOK</span><h2>Data preview</h2></div><span className="preview-count">First {formatNumber(inspection.preview.length)} rows</span></div><div className="columns-card table-preview"><div className="table-scroll"><table><thead><tr>{inspection.profile.columns.map((column) => <th key={column.name}>{column.name}</th>)}</tr></thead><tbody>{inspection.preview.slice(0, 8).map((row, rowIndex) => <tr key={rowIndex}>{inspection.profile.columns.map((column) => <td key={`${rowIndex}-${column.name}`}>{formatCell(row[column.name])}</td>)}</tr>)}</tbody></table></div></div></section>
          </>}
          {analysisHistory.length > 0 && <section className="preview-section"><div className="section-heading"><div><span className="section-kicker">SAVED WORKSPACE</span><h2>Recent analysis history</h2></div><span className="preview-count">{analysisHistory.length} recent runs</span></div><div className="columns-card history-list">{analysisHistory.map((item) => <div key={item.id}><span className="history-kind">{item.analysis_type}</span><strong>{String(item.config_json.dataset_name || "Dataset analysis")}</strong><time>{new Date(item.created_at).toLocaleString()}</time><button className="auth-signout" type="button" onClick={() => downloadAnalysisReport(item)}>Download report</button><details><summary>View saved result</summary><pre>{JSON.stringify(item.result_json, null, 2)}</pre></details></div>)}</div></section>}
          {savedDatasets.length > 0 && <section className="preview-section"><div className="section-heading"><div><span className="section-kicker">PRIVATE STORAGE</span><h2>Saved datasets</h2></div><span className="preview-count">{savedDatasets.length} files</span></div><div className="columns-card history-list">{savedDatasets.map((dataset) => <div key={dataset.id}><span className="history-kind">{dataset.format}</span><strong>{dataset.name}</strong><time>{new Date(dataset.created_at).toLocaleDateString()} · {fileSize(dataset.size_bytes)}</time><button className="auth-signout" type="button" onClick={() => void downloadSavedDataset(dataset)}>Download original</button><button className="auth-signout" type="button" onClick={() => void deleteSavedRecord(dataset)}>Delete</button></div>)}</div></section>}

          <footer className="page-footer"><span>DataInsight <i>·</i> A clearer view of your business</span><span>Processing stays in this workspace <b>◈</b></span></footer>
        </div>
      </main>
    </div>
  );
}

function Metric({ label, value, note, icon, accent = "" }: { label: string; value: string; note: string; icon: string; accent?: string }) {
  return <div className="metric-card"><div className={`metric-icon ${accent}`}>{icon}</div><span className="metric-label">{label}</span><strong>{value}</strong><small>{note}</small></div>;
}
function OptionRow({ checked, onClick, title, description }: { checked: boolean; onClick: () => void; title: string; description: string }) {
  return <button className="option-row" type="button" onClick={onClick} aria-pressed={checked}><span className={`checkbox ${checked ? "checked" : ""}`}>{checked && "✓"}</span><span className="option-copy"><strong>{title}</strong><small>{description}</small></span></button>;
}

function EdaDashboard({ result }: { result: EDAResult }) {
  const missing = result.profile.columns.reduce((total, column) => total + column.null_count, 0);
  return <section className="eda-dashboard" aria-labelledby="eda-title">
    <div className="eda-heading"><div><span className="section-kicker">AUTOMATED EXPLORATION</span><h2 id="eda-title">What your data is showing</h2><p>These findings are calculated from the uploaded records. Associations are signals to investigate, not proof of cause.</p></div><span className="computed-badge"><span>✓</span> Computed from your data</span></div>
    <div className="eda-stat-grid">
      <div><span>NUMERIC FIELDS</span><strong>{result.numeric_summaries.length}</strong><small>with usable values</small></div>
      <div><span>CATEGORY FIELDS</span><strong>{result.categorical_summaries.length}</strong><small>summarized by frequency</small></div>
      <div><span>DATE RANGES</span><strong>{result.date_ranges.length}</strong><small>recognized date fields</small></div>
      <div><span>DATA QUALITY</span><strong>{formatNumber(missing)}</strong><small>missing cells · {formatNumber(result.profile.duplicate_rows)} duplicates</small></div>
    </div>
    {result.findings.length > 0 && <div className="findings-block"><div className="subsection-title"><h3>Patterns worth a closer look</h3><span>{result.findings.length} evidence-backed findings</span></div><div className="finding-grid">{result.findings.map((finding) => <article className={`finding-card severity-${finding.severity}`} key={finding.evidence_id}><div className="finding-top"><span className="finding-kind">{finding.kind}</span><span className="evidence-id">{finding.evidence_id.toUpperCase()}</span></div><h4>{finding.title}</h4><p>{finding.explanation}</p></article>)}</div></div>}
    {result.charts.length > 0 && <div className="charts-block"><div className="subsection-title"><h3>Distributions</h3><span>Interactive · bounded summaries</span></div><div className="chart-grid">{result.charts.map((chart) => <article className="chart-card" key={chart.chart_id}><div className="chart-title"><span className="chart-mark">▥</span><h4>{chart.title}</h4></div><EDAChart chart={chart} /></article>)}</div></div>}
    {result.numeric_summaries.length > 0 && <div className="summary-block"><div className="subsection-title"><h3>Numeric summary</h3><span>Non-finite values are excluded from these statistics</span></div><div className="table-scroll"><table className="eda-table"><thead><tr><th>FIELD</th><th>COUNT</th><th>MEAN</th><th>MEDIAN</th><th>RANGE</th><th>IQR FLAGS</th></tr></thead><tbody>{result.numeric_summaries.map((summary) => <tr key={summary.field}><td><strong>{summary.field}</strong></td><td>{formatNumber(summary.count)}</td><td>{summary.mean.toLocaleString(undefined,{maximumFractionDigits:2})}</td><td>{summary.median.toLocaleString(undefined,{maximumFractionDigits:2})}</td><td>{summary.minimum.toLocaleString(undefined,{maximumFractionDigits:2})} – {summary.maximum.toLocaleString(undefined,{maximumFractionDigits:2})}</td><td>{formatNumber(summary.outlier_count)}</td></tr>)}</tbody></table></div></div>}
    {result.associations.length > 0 && <div className="summary-block"><div className="subsection-title"><h3>Numeric relationships</h3><span>Spearman rank correlation · strongest first</span></div><div className="association-list">{result.associations.slice(0,5).map((association) => <div className="association-row" key={`${association.left_field}-${association.right_field}`}><span>{association.left_field}</span><i>↔</i><span>{association.right_field}</span><div className="association-track"><i style={{width:`${Math.abs(association.spearman_rho)*100}%`}} /></div><strong className={association.spearman_rho < 0 ? "negative-rho" : ""}>{association.spearman_rho > 0 ? "+" : ""}{association.spearman_rho.toFixed(2)}</strong><small>{formatNumber(association.complete_rows)} rows</small></div>)}</div></div>}
    {result.date_ranges.length > 0 && <div className="summary-block"><div className="subsection-title"><h3>Time coverage</h3><span>Parsed date values</span></div><div className="date-grid">{result.date_ranges.map((range) => <div className="date-card" key={range.field}><span>{range.field}</span><strong>{new Date(range.start).toLocaleDateString()} – {new Date(range.end).toLocaleDateString()}</strong><small>{formatNumber(range.valid_count)} valid dates</small></div>)}</div></div>}
    {result.findings.length === 0 && result.charts.length === 0 && <div className="empty-analysis">We couldn’t find enough usable variation for summaries yet. Review the detected field types and data quality above.</div>}
  </section>;
}
