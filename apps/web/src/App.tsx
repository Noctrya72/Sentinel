import { useEffect, useMemo, useState } from "react";
import QRCode from "qrcode";
import {
  Activity, AlertTriangle, ArrowUpRight, Bot, Check, ChevronRight, CircleCheck,
  Clock3, Code2, Command, Cpu, FolderGit2, Globe2, LayoutDashboard, Moon,
  Plus, Radar, RefreshCw, Search, Settings, Shield, ShieldCheck, SlidersHorizontal,
  Sun, X, Zap, Trash2, Download, Clipboard, Smartphone, QrCode, CheckCircle2
} from "lucide-react";

type Page = "overview" | "projects" | "diagnostics" | "monitoring" | "activity" | "devices" | "agent" | "settings";
type Theme = "system" | "light" | "dark";
type Project = { id: string; name: string; path: string; repository_url?: string | null };
type Health = { status: string; database: string; version: string };
type ScanReport = { root: string; scanned_at: string; file_count: number; directory_count: number; extension_counts: Record<string, number>; technologies: string[]; files: string[]; listed_file_count: number; truncated: boolean; read_only: boolean };
type DiagnosticFinding = { code: string; severity: string; title: string; message: string; file?: string | null; line?: number | null; evidence?: string | null; recommendation?: string | null };
type DiagnosticReport = { root: string; diagnosed_at: string; files_inspected: number; truncated: boolean; read_only: boolean; network_checks_performed: boolean; external_urls_found: number; findings_count: number; severity_counts: Record<string, number>; findings: DiagnosticFinding[]; notes: string[] };
type EventItem = { id: number; title: string; detail: string; time: string; kind: "success" | "info" | "warning" };
type MonitoringFile = { path: string; extension: string; size_bytes: number; selected: boolean };
type MonitoringURL = {
  id?: string; file_path: string; url: string; line_number: number; discovered_at?: string;
  latest_status?: string | null; latest_http_status_code?: number | null; last_checked_at?: string | null; latest_error?: string | null;
};
type URLMonitoringSettings = { enabled: boolean; check_time_1: string; check_time_2: string; timezone: string; saved?: boolean };
type URLCheckRun = { id: string; triggered_by: string; status: string; checked_count: number; error_count: number; error_message?: string | null; started_at: string; completed_at?: string | null };
type PairingAddress = { host: string; url: string };
type MobilePairing = { session_id: string; code: string; instance_id: string; expires_at: string; expires_in_seconds: number; lan_addresses: PairingAddress[] };
type MobileDevice = { id: string; name: string; platform: string; status: string; created_at?: string | null; approved_at?: string | null; last_seen_at?: string | null; revoked_at?: string | null };
const defaultURLMonitoringSettings: URLMonitoringSettings = { enabled: false, check_time_1: "08:00", check_time_2: "20:00", timezone: "Europe/Paris" };

const navigation: { id: Page; label: string; icon: typeof LayoutDashboard; group: string }[] = [
  { id: "overview", label: "Vue d'ensemble", icon: LayoutDashboard, group: "ESPACE DE TRAVAIL" },
  { id: "projects", label: "Projets", icon: FolderGit2, group: "ESPACE DE TRAVAIL" },
  { id: "diagnostics", label: "Diagnostics", icon: AlertTriangle, group: "ESPACE DE TRAVAIL" },
  { id: "monitoring", label: "Surveillance", icon: Radar, group: "ESPACE DE TRAVAIL" },
  { id: "activity", label: "Journal d'activité", icon: Activity, group: "ESPACE DE TRAVAIL" },
  { id: "devices", label: "Appareils mobiles", icon: Smartphone, group: "SENTINEL" },
  { id: "agent", label: "Agent IA", icon: Bot, group: "SENTINEL" },
  { id: "settings", label: "Paramètres", icon: Settings, group: "SENTINEL" },
];
const copy: Record<Page, { eyebrow: string; title: string; description: string }> = {
  overview: { eyebrow: "CENTRE DE CONTRÔLE", title: "Vue d'ensemble", description: "Gardez une vue claire sur l'état de vos projets." },
  projects: { eyebrow: "ESPACE DE TRAVAIL", title: "Mes projets", description: "Centralisez les dossiers que Sentinel doit connaître." },
  diagnostics: { eyebrow: "ANALYSE STATIQUE", title: "Diagnostics", description: "Détectez des anomalies locales sans modifier vos fichiers." },
  monitoring: { eyebrow: "OBSERVABILITÉ", title: "Surveillance", description: "Préparez les contrôles et les vérifications de vos projets." },
  activity: { eyebrow: "TRAÇABILITÉ", title: "Journal d'activité", description: "Retrouvez les opérations effectuées pendant cette session." },
  devices: { eyebrow: "SENTINEL MOBILE", title: "Appareils mobiles", description: "Associez un téléphone par QR code et gérez ses accès." },
  agent: { eyebrow: "AUTOMATISATION", title: "Agent Sentinel", description: "Définissez le niveau d'autonomie souhaité pour vos projets." },
  settings: { eyebrow: "CONFIGURATION", title: "Paramètres", description: "Personnalisez votre environnement Sentinel." },
};

const SENSITIVE_QUERY_KEY = /(token|secret|password|passwd|api[_-]?key|authorization|auth|signature|credential|client[_-]?secret)/i;

function redactMonitoringUrl(value: string): string {
  try {
    const parsed = new URL(value);
    if (parsed.username) parsed.username = "REDACTED";
    if (parsed.password) parsed.password = "REDACTED";
    for (const [key] of [...parsed.searchParams.entries()]) {
      if (SENSITIVE_QUERY_KEY.test(key)) parsed.searchParams.set(key, "REDACTED");
    }
    if (parsed.hash && SENSITIVE_QUERY_KEY.test(parsed.hash)) parsed.hash = "#REDACTED";
    return parsed.toString();
  } catch {
    return value.replace(/([?&](?:token|secret|password|passwd|api[_-]?key|authorization|auth|signature|credential|client[_-]?secret)=)[^&#\s]*/gi, "$1REDACTED");
  }
}

function redactMonitoringText(value: string): string {
  return value.replace(/https?:\/\/[^\s"']+/gi, match => redactMonitoringUrl(match));
}

function assessMonitoringResult(status: string | null, httpStatusCode: number | null): string {
  if (!status) return "not_checked";
  if (status === "ok") return "accessible";
  if (status === "blocked") return "blocked_by_sentinel_policy";
  if (status === "timeout") return "connection_timeout";
  if (status === "network_error") return "network_or_dns_error";
  if (status === "redirect_error") return "redirect_requires_review";
  if (status === "http_error") {
    if (httpStatusCode === 400) return "bad_request_server_reachable_request_may_be_incomplete";
    if (httpStatusCode === 401 || httpStatusCode === 403) return "access_restricted_not_proof_of_missing_resource";
    if (httpStatusCode === 404 || httpStatusCode === 410) return "resource_may_be_missing_confirm_before_replacement";
    if (httpStatusCode === 429) return "rate_limited_retry_later";
    if (httpStatusCode !== null && httpStatusCode >= 500) return "remote_server_error";
    return "http_response_requires_review";
  }
  return "requires_review";
}

export default function App() {
  const [page, setPage] = useState<Page>("overview");
  const [theme, setTheme] = useState<Theme>(() => (localStorage.getItem("sentinel-theme") as Theme) || "system");
  const [autonomy, setAutonomy] = useState(() => localStorage.getItem("sentinel-autonomy") || "approval");
  const [health, setHealth] = useState<Health | null>(null);
  const [projects, setProjects] = useState<Project[]>([]);
  const [loading, setLoading] = useState(true);
  const [showAdd, setShowAdd] = useState(false);
  const [name, setName] = useState("");
  const [path, setPath] = useState("");
  const [repositoryUrl, setRepositoryUrl] = useState("");
  const [error, setError] = useState("");
  const [search, setSearch] = useState("");
  const [scanReport, setScanReport] = useState<ScanReport | null>(null);
  const [diagnosticReport, setDiagnosticReport] = useState<DiagnosticReport | null>(null);
  const [diagnosingId, setDiagnosingId] = useState<string | null>(null);
  const [diagnosticError, setDiagnosticError] = useState("");
  const [scanningId, setScanningId] = useState<string | null>(null);
  const [scanError, setScanError] = useState("");
  const [events, setEvents] = useState<EventItem[]>([]);
  const [lastRefresh, setLastRefresh] = useState<Date | null>(null);
  const [monitoringProjectId, setMonitoringProjectId] = useState("");
  const [monitoringFiles, setMonitoringFiles] = useState<MonitoringFile[]>([]);
  const [monitoringSelectedPaths, setMonitoringSelectedPaths] = useState<string[]>([]);
  const [monitoringUrls, setMonitoringUrls] = useState<MonitoringURL[]>([]);
  const [monitoringFileSearch, setMonitoringFileSearch] = useState("");
  const [monitoringLoading, setMonitoringLoading] = useState(false);
  const [monitoringSaving, setMonitoringSaving] = useState(false);
  const [monitoringRefreshing, setMonitoringRefreshing] = useState(false);
  const [monitoringError, setMonitoringError] = useState("");
  const [monitoringMessage, setMonitoringMessage] = useState("");
  const [monitoringSettings, setMonitoringSettings] = useState<URLMonitoringSettings>(defaultURLMonitoringSettings);
  const [monitoringSettingsSaving, setMonitoringSettingsSaving] = useState(false);
  const [monitoringChecking, setMonitoringChecking] = useState(false);
  const [monitoringExporting, setMonitoringExporting] = useState(false);
  const [monitoringCopying, setMonitoringCopying] = useState(false);
  const [monitoringHistory, setMonitoringHistory] = useState<URLCheckRun[]>([]);
  const [mobilePairing, setMobilePairing] = useState<MobilePairing | null>(null);
  const [mobileQrUrl, setMobileQrUrl] = useState("");
  const [mobileQrImage, setMobileQrImage] = useState("");
  const [mobilePendingDevice, setMobilePendingDevice] = useState<MobileDevice | null>(null);
  const [mobileDevices, setMobileDevices] = useState<MobileDevice[]>([]);
  const [mobileError, setMobileError] = useState("");
  const [mobileMessage, setMobileMessage] = useState("");
  const [mobileActionBusy, setMobileActionBusy] = useState(false);

  useEffect(() => { document.documentElement.dataset.theme = theme; localStorage.setItem("sentinel-theme", theme); }, [theme]);
  useEffect(() => { localStorage.setItem("sentinel-autonomy", autonomy); }, [autonomy]);

  useEffect(() => {
    let active = true;
    if (!mobilePairing || !mobileQrUrl) { setMobileQrImage(""); return; }
    const payload = {
      type: "sentinel-pairing", version: 1, server_url: mobileQrUrl,
      session_id: mobilePairing.session_id, code: mobilePairing.code,
      instance_id: mobilePairing.instance_id, expires_at: mobilePairing.expires_at,
    };
    QRCode.toDataURL(JSON.stringify(payload), {
      width: 300, margin: 2, errorCorrectionLevel: "Q",
      color: { dark: "#102018", light: "#ffffff" },
    }).then(value => { if (active) setMobileQrImage(value); })
      .catch(() => { if (active) setMobileError("Impossible de générer le QR code."); });
    return () => { active = false; };
  }, [mobilePairing, mobileQrUrl]);

  useEffect(() => {
    if (page !== "devices") return;
    let active = true;
    const loadDevices = async () => {
      try {
        const response = await fetch("/api/mobile/devices");
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "Impossible de charger les appareils.");
        if (active) setMobileDevices((data.devices || []) as MobileDevice[]);
      } catch (e) {
        if (active) setMobileError(e instanceof Error ? e.message : "Erreur de chargement des appareils.");
      }
    };
    const loadPending = async () => {
      if (!mobilePairing) return;
      try {
        const response = await fetch(`/api/mobile/pairings/${mobilePairing.session_id}`);
        const data = await response.json();
        if (!response.ok) throw new Error(data.detail || "Impossible de vérifier le QR code.");
        if (active) {
          setMobilePendingDevice(data.pending_device || null);
          if (data.status === "expired" || data.status === "rejected") {
            setMobileMessage(data.status === "expired" ? "Le QR code a expiré." : "La demande a été refusée.");
            setMobilePairing(null);
          }
        }
      } catch (e) {
        if (active) setMobileError(e instanceof Error ? e.message : "Erreur de vérification.");
      }
    };
    void loadDevices();
    void loadPending();
    const interval = window.setInterval(() => { void loadDevices(); void loadPending(); }, 2500);
    return () => { active = false; window.clearInterval(interval); };
  }, [page, mobilePairing]);

  async function refresh() {
    setLoading(true);
    try {
      const [h, p] = await Promise.all([
        fetch("/api/health").then(r => { if (!r.ok) throw new Error("API indisponible"); return r.json(); }),
        fetch("/api/projects").then(r => { if (!r.ok) throw new Error("Projets indisponibles"); return r.json(); }),
      ]);
      setHealth(h); setProjects(p); setLastRefresh(new Date());
    } catch { setHealth(null); }
    finally { setLoading(false); }
  }
  useEffect(() => { void refresh(); }, []);
  useEffect(() => {
    if (projects.length && !projects.some(project => project.id === monitoringProjectId)) {
      setMonitoringProjectId(projects[0].id);
    }
  }, [projects, monitoringProjectId]);
  useEffect(() => {
    if (page === "monitoring" && monitoringProjectId) void loadUrlMonitoring(monitoringProjectId);
  }, [page, monitoringProjectId]);
  useEffect(() => {
    if (page !== "monitoring" || !monitoringProjectId) return;
    let active = true;
    const pollInventory = async () => {
      try {
        const [urlsResponse, historyResponse] = await Promise.all([
          fetch(`/api/projects/${monitoringProjectId}/url-monitoring/urls`),
          fetch(`/api/projects/${monitoringProjectId}/url-monitoring/history`),
        ]);
        if (!urlsResponse.ok || !historyResponse.ok) return;
        const [urlsData, historyData] = await Promise.all([urlsResponse.json(), historyResponse.json()]);
        if (active) {
          setMonitoringUrls((urlsData.urls || []) as MonitoringURL[]);
          setMonitoringHistory((historyData.runs || []) as URLCheckRun[]);
        }
      } catch {
        // Keep the last successful inventory visible during transient local API errors.
      }
    };
    const intervalId = window.setInterval(() => { void pollInventory(); }, 30_000);
    return () => { active = false; window.clearInterval(intervalId); };
  }, [page, monitoringProjectId]);
  function log(title: string, detail: string, kind: EventItem["kind"]) {
    setEvents(prev => [{ id: Date.now(), title, detail, time: new Date().toLocaleTimeString("fr-FR", { hour: "2-digit", minute: "2-digit" }), kind }, ...prev]);
  }
  async function scanProject(project: Project) {
    setScanningId(project.id); setScanError(""); setScanReport(null);
    try {
      const response = await fetch(`/api/projects/${project.id}/scan`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "L'analyse a échoué.");
      setScanReport(data as ScanReport); log("Analyse terminée", `${project.name} · ${data.file_count} fichiers inspectés`, "success");
      setPage("projects");
    } catch (e) {
      const message = e instanceof Error ? e.message : "Erreur inconnue";
      setScanError(message); log("Échec de l'analyse", `${project.name} · ${message}`, "warning");
    } finally { setScanningId(null); }
  }
  async function diagnoseProject(project: Project) {
    setDiagnosingId(project.id); setDiagnosticError(""); setDiagnosticReport(null);
    try {
      const response = await fetch(`/api/projects/${project.id}/diagnostics`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Le diagnostic a échoué.");
      setDiagnosticReport(data as DiagnosticReport);
      log("Diagnostic terminé", `${project.name} · ${data.findings_count} constat(s)`, data.findings_count ? "info" : "success");
      setPage("diagnostics");
    } catch (e) {
      const message = e instanceof Error ? e.message : "Erreur inconnue";
      setDiagnosticError(message); log("Échec du diagnostic", `${project.name} · ${message}`, "warning");
    } finally { setDiagnosingId(null); }
  }
  async function loadUrlMonitoring(projectId: string) {
    setMonitoringLoading(true); setMonitoringError(""); setMonitoringMessage("");
    try {
      const [filesResponse, urlsResponse, settingsResponse, historyResponse] = await Promise.all([
        fetch(`/api/projects/${projectId}/url-monitoring/files`),
        fetch(`/api/projects/${projectId}/url-monitoring/urls`),
        fetch(`/api/projects/${projectId}/url-monitoring/settings`),
        fetch(`/api/projects/${projectId}/url-monitoring/history`),
      ]);
      const [filesData, urlsData, settingsData, historyData] = await Promise.all([
        filesResponse.json(), urlsResponse.json(), settingsResponse.json(), historyResponse.json(),
      ]);
      if (!filesResponse.ok) throw new Error(filesData.detail || "Impossible de charger les fichiers.");
      if (!urlsResponse.ok) throw new Error(urlsData.detail || "Impossible de charger les URL.");
      if (!settingsResponse.ok) throw new Error(settingsData.detail || "Impossible de charger les paramètres de surveillance.");
      if (!historyResponse.ok) throw new Error(historyData.detail || "Impossible de charger l'historique.");
      const nextFiles = (filesData.files || []) as MonitoringFile[];
      setMonitoringFiles(nextFiles);
      setMonitoringSelectedPaths(nextFiles.filter(file => file.selected).map(file => file.path));
      setMonitoringUrls((urlsData.urls || []) as MonitoringURL[]);
      setMonitoringSettings({
        enabled: Boolean(settingsData.enabled),
        check_time_1: settingsData.check_time_1 || "08:00",
        check_time_2: settingsData.check_time_2 || "20:00",
        timezone: settingsData.timezone || "Europe/Paris",
        saved: Boolean(settingsData.saved),
      });
      setMonitoringHistory((historyData.runs || []) as URLCheckRun[]);
    } catch (e) {
      setMonitoringError(e instanceof Error ? e.message : "Erreur inconnue");
      setMonitoringFiles([]); setMonitoringSelectedPaths([]); setMonitoringUrls([]);
    } finally { setMonitoringLoading(false); }
  }

  async function saveURLMonitoringSettings() {
    if (!monitoringProjectId) return;
    setMonitoringSettingsSaving(true); setMonitoringError(""); setMonitoringMessage("");
    try {
      const response = await fetch(`/api/projects/${monitoringProjectId}/url-monitoring/settings`, {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify(monitoringSettings),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail ? JSON.stringify(data.detail) : "Impossible d'enregistrer les paramètres.");
      setMonitoringSettings(data as URLMonitoringSettings);
      setMonitoringMessage(data.enabled
        ? `Surveillance activée : contrôles à ${data.check_time_1} et ${data.check_time_2} (${data.timezone}).`
        : "Surveillance automatique désactivée. Les contrôles manuels restent disponibles.");
      log("Paramètres de surveillance enregistrés", `${data.check_time_1} · ${data.check_time_2} · ${data.enabled ? "activée" : "désactivée"}`, "success");
    } catch (e) {
      setMonitoringError(e instanceof Error ? e.message : "Erreur inconnue");
    } finally { setMonitoringSettingsSaving(false); }
  }

  async function runManualURLCheck() {
    if (!monitoringProjectId) return;
    setMonitoringChecking(true); setMonitoringError(""); setMonitoringMessage("");
    try {
      const response = await fetch(`/api/projects/${monitoringProjectId}/url-monitoring/check`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "La vérification des URL a échoué.");
      await loadUrlMonitoring(monitoringProjectId);
      setMonitoringMessage(data.status === "empty"
        ? "Aucune URL à vérifier. Sélectionne d'abord des fichiers."
        : data.status === "failed"
          ? `Le contrôle n'a pas pu aboutir : ${data.error_message || "erreur inconnue"}`
          : `Contrôle terminé : ${data.checked_count} URL vérifiée(s), ${data.error_count} résultat(s) à examiner.`);
      log("Contrôle HTTP terminé", `${data.checked_count} URL · ${data.error_count} erreur(s)`, data.error_count ? "warning" : "success");
    } catch (e) {
      setMonitoringError(e instanceof Error ? e.message : "Erreur inconnue");
    } finally { setMonitoringChecking(false); }
  }

  async function saveUrlMonitoringSelection() {
    if (!monitoringProjectId) return;
    setMonitoringSaving(true); setMonitoringError(""); setMonitoringMessage("");
    try {
      const response = await fetch(`/api/projects/${monitoringProjectId}/url-monitoring/files`, {
        method: "PUT", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ files: monitoringSelectedPaths }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Impossible d'enregistrer la sélection.");
      const summary = `${data.selected_files} fichier(s) sélectionné(s) · ${data.url_count} URL trouvée(s).${data.skipped_files?.length ? ` ${data.skipped_files.length} fichier(s) ignoré(s) car non UTF-8.` : ""}`;
      log("Fichiers de surveillance enregistrés", `${data.selected_files} fichier(s) · ${data.url_count} URL`, "success");
      await loadUrlMonitoring(monitoringProjectId);
      setMonitoringMessage(summary);
    } catch (e) {
      setMonitoringError(e instanceof Error ? e.message : "Erreur inconnue");
    } finally { setMonitoringSaving(false); }
  }

  async function refreshUrlMonitoring() {
    if (!monitoringProjectId) return;
    setMonitoringRefreshing(true); setMonitoringError(""); setMonitoringMessage("");
    try {
      const response = await fetch(`/api/projects/${monitoringProjectId}/url-monitoring/refresh`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Impossible d'actualiser les URL.");
      setMonitoringUrls((data.urls || []) as MonitoringURL[]);
      setMonitoringMessage(`${data.url_count} URL trouvée(s) dans ${data.selected_files} fichier(s) sélectionné(s).`);
      if (data.skipped_files?.length) setMonitoringMessage(prev => `${prev} ${data.skipped_files.length} fichier(s) ignoré(s).`);
      log("Inventaire des URL actualisé", `${data.url_count} URL détectée(s)`, "success");
    } catch (e) {
      setMonitoringError(e instanceof Error ? e.message : "Erreur inconnue");
    } finally { setMonitoringRefreshing(false); }
  }

  function buildMonitoringExportBase() {
    if (!monitoringProjectId) return null;
    const project = projects.find(item => item.id === monitoringProjectId);
    const statusCounts = monitoringUrls.reduce<Record<string, number>>((counts, item) => {
      const status = item.latest_status || "not_checked";
      counts[status] = (counts[status] || 0) + 1;
      return counts;
    }, {});
    const accessibleCount = monitoringUrls.filter(item => item.latest_status === "ok").length;
    const notCheckedCount = monitoringUrls.filter(item => !item.latest_status).length;
    const needsReviewCount = monitoringUrls.length - accessibleCount - notCheckedCount;

    return {
      format: "sentinel-url-monitoring",
      format_version: "1.0",
      exported_at: new Date().toISOString(),
      sentinel: { version: health?.version || "0.1.0", module: "URL monitoring" },
      project: {
        id: monitoringProjectId,
        name: project?.name || "Projet local",
        root_label: project?.name || "Projet local",
      },
      monitoring: {
        settings: {
          enabled: monitoringSettings.enabled,
          check_time_1: monitoringSettings.check_time_1,
          check_time_2: monitoringSettings.check_time_2,
          timezone: monitoringSettings.timezone,
        },
        selected_files: [...monitoringSelectedPaths].sort(),
        selected_file_count: monitoringSelectedPaths.length,
        summary: {
          url_count: monitoringUrls.length,
          accessible_count: accessibleCount,
          needs_review_count: needsReviewCount,
          not_checked_count: notCheckedCount,
          latest_status_counts: statusCounts,
          history_runs_available: monitoringHistory.length,
        },
        urls: monitoringUrls.map(item => ({
          file_path: item.file_path,
          line_number: item.line_number,
          url: redactMonitoringUrl(item.url),
          discovered_at: item.discovered_at || null,
          latest_result: {
            assessment: assessMonitoringResult(item.latest_status || null, item.latest_http_status_code ?? null),
            status: item.latest_status || "not_checked",
            http_status_code: item.latest_http_status_code ?? null,
            checked_at: item.last_checked_at || null,
            error_message: item.latest_error ? redactMonitoringText(item.latest_error) : null,
          },
        })),
      },
      history: [] as unknown[],
      export_notes: [
        "Les URL sont présentes dans les fichiers du projet sélectionnés par l'utilisateur.",
        "Les valeurs de paramètres d'URL pouvant contenir des secrets sont masquées dans cet export.",
        "Une réponse HTTP non-2xx ne prouve pas à elle seule qu'une URL est cassée.",
      ],
    };
  }

  async function buildMonitoringExport() {
    const payload = buildMonitoringExportBase();
    if (!payload || !monitoringProjectId) return null;

    // Include per-URL details for each recent run, not only the summary visible in the history list.
    const detailedHistory = await Promise.all(monitoringHistory.map(async run => {
      const response = await fetch(`/api/projects/${monitoringProjectId}/url-monitoring/history/${run.id}`);
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || `Impossible de charger le contrôle ${run.id}.`);
      return {
        ...data.run,
        error_message: typeof data.run?.error_message === "string" ? redactMonitoringText(data.run.error_message) : data.run?.error_message,
        results: (data.results || []).map((result: Record<string, unknown>) => ({
          ...result,
          url: typeof result.url === "string" ? redactMonitoringUrl(result.url) : result.url,
          final_url: typeof result.final_url === "string" ? redactMonitoringUrl(result.final_url) : result.final_url,
          error_message: typeof result.error_message === "string" ? redactMonitoringText(result.error_message) : result.error_message,
          assessment: assessMonitoringResult(
            typeof result.status === "string" ? result.status : null,
            typeof result.http_status_code === "number" ? result.http_status_code : null,
          ),
        })),
      };
    }));
    payload.history = detailedHistory;
    return payload;
  }

  async function exportMonitoringJson() {
    if (!monitoringProjectId) return;
    setMonitoringExporting(true); setMonitoringError("");
    try {
      const payload = await buildMonitoringExport();
      if (!payload) return;
      const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8" });
      const objectUrl = URL.createObjectURL(blob);
      const anchor = document.createElement("a");
      anchor.href = objectUrl;
      anchor.download = `sentinel-url-monitoring-${new Date().toISOString().slice(0, 10)}.json`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(objectUrl);
      log("Rapport de surveillance exporté", `${monitoringUrls.length} URL · ${monitoringHistory.length} contrôle(s) détaillé(s)`, "success");
      setMonitoringMessage("Rapport JSON de surveillance exporté, avec les URL accessibles et les résultats à examiner.");
    } catch (e) {
      setMonitoringError(e instanceof Error ? e.message : "Impossible de préparer l'export JSON.");
    } finally { setMonitoringExporting(false); }
  }

  async function copyMonitoringForAI() {
    if (!monitoringProjectId) return;
    setMonitoringCopying(true); setMonitoringError("");
    try {
      const payload = await buildMonitoringExport();
      if (!payload) return;
      const prompt = [
        "Tu es un ingénieur logiciel senior spécialisé dans le diagnostic de liens et d'API.",
        "Analyse le rapport de surveillance HTTP Sentinel ci-dessous, sans supposer qu'un statut HTTP non-2xx signifie que l'URL est cassée.",
        "Distingue les URL accessibles, les réponses HTTP indiquant une requête incomplète (notamment 400), les restrictions d'accès (401/403), les limitations (429), les ressources possiblement absentes (404/410), les erreurs serveur (5xx), les redirections, les blocages de sécurité et les problèmes réseau.",
        "Pour les API, tiens compte du fait qu'une URL peut nécessiter des paramètres ou des en-têtes ajoutés dynamiquement par le code appelant. Ne conclus pas qu'elle est cassée sans preuves suffisantes.",
        "Repère les problèmes récurrents dans l'historique, cite les fichiers et lignes concernés et propose des vérifications ou des pages de remplacement uniquement lorsque cela est justifié.",
        "N'invente pas de contenu, ne prétends pas avoir visité une page si le rapport ne le prouve pas, et ne modifie aucun fichier. Toute correction doit rester une proposition à faire valider par l'utilisateur.",
        "Les éventuelles clés, jetons et valeurs sensibles des paramètres d'URL ont été masqués dans le rapport.",
        "",
        JSON.stringify(payload, null, 2),
      ].join("\n");
      await navigator.clipboard.writeText(prompt);
      log("Rapport de surveillance copié", "Données HTTP et consigne d'analyse copiées pour une IA", "success");
      setMonitoringMessage("Rapport de surveillance et consigne d'analyse copiés dans le presse-papiers.");
    } catch (e) {
      setMonitoringError(e instanceof Error ? e.message : "Impossible de copier le rapport. Vérifie l'accès au presse-papiers.");
    } finally { setMonitoringCopying(false); }
  }

  function toggleMonitoringFile(path: string) {
    if (monitoringSelectedPaths.includes(path)) {
      setMonitoringSelectedPaths(monitoringSelectedPaths.filter(item => item !== path));
      setMonitoringError("");
      return;
    }
    if (monitoringSelectedPaths.length >= 1000) {
      setMonitoringError("La sélection est limitée à 1 000 fichiers.");
      return;
    }
    setMonitoringSelectedPaths([...monitoringSelectedPaths, path]);
    setMonitoringError("");
  }

  async function addProject(event: React.FormEvent) {
    event.preventDefault(); setError("");
    try {
      const response = await fetch("/api/projects", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ name, path, repository_url: repositoryUrl || null }) });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Impossible d'ajouter ce projet.");
      setName(""); setPath(""); setRepositoryUrl(""); setShowAdd(false);
      log("Projet ajouté", data.name, "success"); await refresh(); setPage("projects");
    } catch (e) { setError(e instanceof Error ? e.message : "Erreur inconnue"); }
  }
  async function deleteProject(project: Project) {
    const confirmed = window.confirm(
      `Supprimer « ${project.name} » de Sentinel ?\\n\\nSeul l'enregistrement dans Sentinel sera supprimé. Le dossier et ses fichiers sur ton ordinateur ne seront pas touchés.`
    );
    if (!confirmed) return;
    try {
      const response = await fetch(`/api/projects/${project.id}`, { method: "DELETE" });
      if (!response.ok) {
        const data = await response.json().catch(() => ({}));
        throw new Error(data.detail || "Impossible de supprimer ce projet.");
      }
      if (scanReport?.root === project.path) setScanReport(null);
      if (diagnosticReport?.root === project.path) setDiagnosticReport(null);
      log("Projet supprimé", `${project.name} · enregistrement local uniquement`, "info");
      await refresh();
    } catch (e) {
      setScanError(e instanceof Error ? e.message : "Erreur inconnue");
    }
  }

  async function createMobilePairing() {
    setMobileActionBusy(true); setMobileError(""); setMobileMessage(""); setMobilePendingDevice(null);
    try {
      const response = await fetch("/api/mobile/pairings", { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Impossible de créer le QR code.");
      const pairing = data as MobilePairing;
      if (!pairing.lan_addresses?.length) throw new Error("Aucune adresse réseau privée détectée. Vérifie que le PC est connecté au Wi-Fi ou au réseau local.");
      setMobilePairing(pairing);
      setMobileQrUrl(pairing.lan_addresses[0].url);
      setMobileMessage("QR code créé. Scanne-le avec Sentinel Mobile, puis approuve le téléphone ici.");
    } catch (e) {
      setMobileError(e instanceof Error ? e.message : "Erreur inconnue.");
    } finally { setMobileActionBusy(false); }
  }

  async function approveMobileDevice() {
    if (!mobilePairing) return;
    setMobileActionBusy(true); setMobileError("");
    try {
      const response = await fetch(`/api/mobile/pairings/${mobilePairing.session_id}/approve`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Impossible d'approuver cet appareil.");
      setMobileMessage(`Appareil ${data.device?.name || "mobile"} associé avec succès.`);
      setMobilePairing(null); setMobilePendingDevice(null);
      const devices = await fetch("/api/mobile/devices").then(r => r.json());
      setMobileDevices((devices.devices || []) as MobileDevice[]);
    } catch (e) {
      setMobileError(e instanceof Error ? e.message : "Erreur inconnue.");
    } finally { setMobileActionBusy(false); }
  }

  async function rejectMobileDevice() {
    if (!mobilePairing) return;
    setMobileActionBusy(true); setMobileError("");
    try {
      const response = await fetch(`/api/mobile/pairings/${mobilePairing.session_id}/reject`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Impossible de refuser cette demande.");
      setMobileMessage("Demande d'association refusée.");
      setMobilePairing(null); setMobilePendingDevice(null);
    } catch (e) {
      setMobileError(e instanceof Error ? e.message : "Erreur inconnue.");
    } finally { setMobileActionBusy(false); }
  }

  async function revokeMobileDevice(device: MobileDevice) {
    if (!window.confirm(`Révoquer l'accès de « ${device.name} » à Sentinel ?`)) return;
    setMobileActionBusy(true); setMobileError("");
    try {
      const response = await fetch(`/api/mobile/devices/${device.id}/revoke`, { method: "POST" });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || "Impossible de révoquer cet appareil.");
      setMobileDevices(current => current.map(item => item.id === device.id ? data.device as MobileDevice : item));
      setMobileMessage(`Accès révoqué pour ${device.name}.`);
    } catch (e) {
      setMobileError(e instanceof Error ? e.message : "Erreur inconnue.");
    } finally { setMobileActionBusy(false); }
  }

  function buildDiagnosticExport() {
    if (!diagnosticReport) return null;
    const project = projects.find(p => p.path === diagnosticReport.root);
    return {
      format: "sentinel-diagnostic",
      format_version: "1.0",
      exported_at: new Date().toISOString(),
      sentinel: { version: health?.version || "0.1.0", diagnostic_engine: "1.0" },
      project: {
        name: project?.name || null,
        root_label: project?.name || "Projet local",
      },
      report: {
        diagnosed_at: diagnosticReport.diagnosed_at,
        read_only: diagnosticReport.read_only,
        files_inspected: diagnosticReport.files_inspected,
        truncated: diagnosticReport.truncated,
        network_checks_performed: diagnosticReport.network_checks_performed,
        external_urls_found: diagnosticReport.external_urls_found,
        findings_count: diagnosticReport.findings_count,
        severity_counts: diagnosticReport.severity_counts,
        findings: diagnosticReport.findings,
        notes: diagnosticReport.notes,
      },
    };
  }

  function exportDiagnosticJson() {
    const payload = buildDiagnosticExport();
    if (!payload) return;
    const blob = new Blob([JSON.stringify(payload, null, 2)], { type: "application/json;charset=utf-8" });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `sentinel-diagnostic-${new Date().toISOString().slice(0, 10)}.json`;
    document.body.appendChild(anchor);
    anchor.click();
    anchor.remove();
    URL.revokeObjectURL(url);
    log("Rapport exporté", "Diagnostic JSON prêt à être partagé", "success");
  }

  async function copyDiagnosticForAI() {
    const payload = buildDiagnosticExport();
    if (!payload) return;
    const prompt = [
      "Tu es un ingénieur logiciel senior. Analyse le rapport de diagnostic Sentinel ci-dessous.",
      "Identifie les problèmes prioritaires, distingue les vrais problèmes des faux positifs et explique les risques.",
      "Propose des corrections précises, avec fichiers et étapes de vérification.",
      "Ne prétends pas avoir modifié les fichiers. N'invente pas de contexte absent du rapport.",
      "Le rapport est une analyse statique en lecture seule ; les URL n'ont pas été vérifiées sur le réseau.",
      "",
      JSON.stringify(payload, null, 2),
    ].join("\\n");
    try {
      await navigator.clipboard.writeText(prompt);
      log("Rapport copié", "Rapport et consigne IA copiés dans le presse-papiers", "success");
    } catch {
      setDiagnosticError("Impossible d'accéder au presse-papiers. Utilise plutôt l'export JSON.");
    }
  }

  const filtered = useMemo(() => projects.filter(p => `${p.name} ${p.path}`.toLowerCase().includes(search.toLowerCase())), [projects, search]);
  const current = copy[page];
  const filteredMonitoringFiles = useMemo(() => monitoringFiles.filter(file =>
    file.path.toLowerCase().includes(monitoringFileSearch.toLowerCase())
  ), [monitoringFiles, monitoringFileSearch]);

  return <div className="app-shell">
    <aside className="sidebar">
      <button className="brand" onClick={() => setPage("overview")} aria-label="Sentinel accueil"><span className="brand-mark"><ShieldCheck size={21}/></span><span className="brand-copy"><strong>Sentinel</strong><small>PROJECT GUARDIAN</small></span></button>
      {["ESPACE DE TRAVAIL", "SENTINEL"].map(group => <div className="nav-section" key={group}><div className="nav-label">{group}</div>{navigation.filter(n => n.group === group).map(item => { const Icon = item.icon; return <button key={item.id} className={`nav-item ${page === item.id ? "active" : ""}`} onClick={() => setPage(item.id)}><Icon size={17}/><span>{item.label}</span>{item.id === "projects" && <em>{projects.length}</em>}</button>; })}</div>)}
      <div className="sidebar-bottom"><div className="local-card"><span className="pulse-dot"/><div><strong>Instance locale</strong><small>{health ? "Connectée · données locales" : "En attente de connexion"}</small></div></div><div className="sidebar-foot"><Shield size={12}/> SENTINEL <span>v0.1.0</span></div></div>
    </aside>
    <main className="main">
      <header className="topbar"><div className="crumb"><span>Sentinel</span><ChevronRight size={13}/><strong>{current.title}</strong></div><div className="top-actions"><span className={`connection ${health ? "online" : "offline"}`}><i/>{health ? "API connectée" : "API hors ligne"}</span><button className="icon-button" title="Actualiser" onClick={() => void refresh()}><RefreshCw size={16}/></button><button className="icon-button" title="Changer le thème" onClick={() => setTheme(theme === "dark" ? "light" : theme === "light" ? "system" : "dark")}>{theme === "light" ? <Sun size={16}/> : <Moon size={16}/>}</button></div></header>
      <div className="page-wrap">
        <section className="page-heading"><div><div className="eyebrow">{current.eyebrow}</div><h1>{current.title}</h1><p>{current.description}</p></div>{(page === "overview" || page === "projects") && <button className="primary-button" onClick={() => setShowAdd(true)}><Plus size={16}/> Nouveau projet</button>}</section>

        {page === "overview" && <>
          <section className="welcome-strip"><div className="welcome-icon"><ShieldCheck size={21}/></div><div><strong>Votre espace de travail est prêt.</strong><p>Ajoutez vos projets, lancez une première analyse et gardez le contrôle sur chaque action.</p></div><span className="welcome-version">BUILD 0.1.0</span></section>
          <section className="stats-grid"><Stat icon={<FolderGit2 size={18}/>} tone="violet" label="Projets enregistrés" value={String(projects.length)} foot="Dossiers connus de Sentinel"/><Stat icon={<CircleCheck size={18}/>} tone="green" label="Services opérationnels" value={health?.database === "ok" ? "1 / 1" : "0 / 1"} foot="API et base de données"/><Stat icon={<Radar size={18}/>} tone="orange" label="Analyses effectuées" value={String(events.filter(e => e.title === "Analyse terminée").length)} foot="Depuis cette session"/><Stat icon={<Cpu size={18}/>} tone="blue" label="Moteur Sentinel" value={health ? "Prêt" : "Arrêté"} foot={health ? `API v${health.version}` : "Démarrez le backend local"}/></section>
          <section className="dashboard-grid"><div className="panel"><PanelTitle title="Projets récents" subtitle="Vos espaces de travail" action={<button className="link-button" onClick={() => setPage("projects")}>Tous les projets <ArrowUpRight size={14}/></button>}/>{projects.length === 0 ? <Empty icon={<FolderGit2 size={22}/>} title="Aucun projet pour le moment" text="Ajoutez un dossier local pour commencer à utiliser Sentinel." action={<button className="secondary-button" onClick={() => setShowAdd(true)}><Plus size={15}/> Ajouter un projet</button>}/> : <div className="project-list">{projects.slice(0,4).map(p => <ProjectRow key={p.id} project={p} scanning={scanningId === p.id} onScan={() => void scanProject(p)} onDelete={() => void deleteProject(p)}/>)}</div>}</div>
          <div className="panel"><PanelTitle title="État du système" subtitle="Composants de base"/><SystemRow label="API Sentinel" value={health ? "Connectée" : "Indisponible"} state={health ? "ok" : "warn"}/><SystemRow label="Base SQLite" value={health?.database === "ok" ? "Opérationnelle" : "Inconnue"} state={health?.database === "ok" ? "ok" : "warn"}/><SystemRow label="Scanner de projets" value="Disponible" state="ok"/><SystemRow label="Surveillance continue" value="Non activée" state="idle"/><SystemRow label="Agent IA" value="Non configuré" state="idle"/><div className="info-note"><ShieldCheck size={16}/><span>Sentinel n'effectue aucune modification automatique à ce stade.</span></div></div></section>
          <section className="panel activity-preview"><PanelTitle title="Activité récente" subtitle="Les dernières opérations de cette session" action={<button className="link-button" onClick={() => setPage("activity")}>Ouvrir le journal <ArrowUpRight size={14}/></button>}/>{events.length ? <EventList events={events.slice(0,4)}/> : <div className="quiet-empty"><Activity size={18}/><span>Aucune activité enregistrée. Vos actions apparaîtront ici.</span></div>}</section>
        </>}

        {page === "projects" && <section className="panel page-panel"><div className="toolbar"><div className="search-box"><Search size={16}/><input value={search} onChange={e => setSearch(e.target.value)} placeholder="Rechercher un projet…"/></div><span className="result-count">{filtered.length} projet(s)</span></div>
          {filtered.length ? <div className="project-list full-list">{filtered.map(p => <ProjectRow key={p.id} project={p} scanning={scanningId === p.id} onScan={() => void scanProject(p)} onDelete={() => void deleteProject(p)}/>)}</div> : <Empty icon={<FolderGit2 size={23}/>} title={search ? "Aucun résultat" : "Votre espace est vide"} text={search ? "Essayez avec un autre nom ou chemin." : "Enregistrez un dossier local pour que Sentinel puisse en analyser la structure."} action={!search ? <button className="secondary-button" onClick={() => setShowAdd(true)}><Plus size={15}/> Ajouter mon premier projet</button> : undefined}/>}
          {scanError && <div className="error-banner"><AlertTriangle size={16}/>{scanError}<button onClick={() => setScanError("")}><X size={14}/></button></div>}
          {scanReport && <div className="scan-report"><div className="report-head"><div><div className="eyebrow">RÉSULTAT DU SCAN</div><h3>{scanReport.root}</h3></div><span className="read-only"><ShieldCheck size={13}/> Lecture seule</span></div><div className="scan-metrics"><Metric value={scanReport.file_count} label="Fichiers"/><Metric value={scanReport.directory_count} label="Dossiers"/><Metric value={scanReport.technologies.length} label="Technologies"/></div><h4>Technologies détectées</h4><div className="tag-list">{scanReport.technologies.length ? scanReport.technologies.map(t => <span className="tag" key={t}>{t}</span>) : <span className="muted">Aucune technologie reconnue.</span>}</div><h4>Extensions principales</h4><div className="tag-list">{Object.entries(scanReport.extension_counts).map(([ext,count]) => <span className="tag" key={ext}>{ext} <b>{count}</b></span>)}</div><details className="file-details"><summary>Consulter les fichiers analysés ({scanReport.listed_file_count})</summary><ul>{scanReport.files.slice(0,80).map(f => <li key={f}>{f}</li>)}</ul></details><p className="report-foot">Aucun fichier n'a été modifié. Le scan porte uniquement sur la structure du dossier.</p></div>}
        </section>}

        {page === "diagnostics" && <section className="panel page-panel">
          <PanelTitle title="Moteur de diagnostic" subtitle="Analyse statique locale · lecture seule"/>
          <div className="notice"><ShieldCheck size={16}/><span>Aucun fichier n'est modifié. Aucun appel réseau n'est effectué et les versions ne sont pas comparées aux registres en ligne.</span></div>
          <div className="project-list full-list">{projects.map(p => <div className="project-row" key={p.id}><div className="project-avatar"><FolderGit2 size={17}/></div><div className="project-info"><strong>{p.name}</strong><small>{p.path}</small></div><button className="primary-button" disabled={diagnosingId === p.id} onClick={() => void diagnoseProject(p)}><AlertTriangle size={14}/>{diagnosingId === p.id ? "Diagnostic…" : "Lancer le diagnostic"}</button></div>)}</div>
          {diagnosticError && <div className="error-banner"><AlertTriangle size={16}/>{diagnosticError}<button onClick={() => setDiagnosticError("")}><X size={14}/></button></div>}
          {diagnosticReport && <div className="scan-report"><div className="report-head"><div><div className="eyebrow">RAPPORT DE DIAGNOSTIC</div><h3>{diagnosticReport.root}</h3></div><span className="read-only"><ShieldCheck size={13}/> Lecture seule</span></div><div className="scan-metrics"><Metric value={diagnosticReport.files_inspected} label="Fichiers inspectés"/><Metric value={diagnosticReport.findings_count} label="Constats"/><Metric value={diagnosticReport.external_urls_found} label="URL repérées"/></div><div className="report-actions"><button className="secondary-button" onClick={exportDiagnosticJson}><Download size={14}/> Exporter en JSON</button><button className="secondary-button" onClick={() => void copyDiagnosticForAI()}><Clipboard size={14}/> Copier pour une IA</button></div><div className="tag-list">{Object.entries(diagnosticReport.severity_counts).map(([level,count]) => <span className="tag" key={level}>{level} <b>{count}</b></span>)}</div>{diagnosticReport.findings.length ? <div className="diagnostic-findings">{diagnosticReport.findings.map((f,i) => <article className="finding-card" key={`${f.code}-${f.file}-${f.line}-${i}`}><div className="finding-top"><strong>{f.title}</strong><span className={`severity severity-${f.severity}`}>{f.severity}</span></div><p>{f.message}</p><small>{f.file || "Projet"}{f.line ? ` · ligne ${f.line}` : ""} · {f.code}</small>{f.evidence && <pre>{f.evidence}</pre>}{f.recommendation && <div className="finding-recommendation">Piste : {f.recommendation}</div>}</article>)}</div> : <div className="quiet-empty"><CircleCheck size={20}/><span>Aucun constat avec les règles actuelles.</span></div>}<ul className="diagnostic-notes">{diagnosticReport.notes.map((note,i) => <li key={i}>{note}</li>)}</ul></div>}
        </section>}

        {page === "monitoring" && <>
          <section className="panel monitoring-schedule-panel">
            <PanelTitle title="Surveillance HTTP" subtitle="Contrôle des URL enregistrées · paramètres propres à ce projet" action={<span className={monitoringSettings.enabled ? "monitor-state active" : "monitor-state"}>{monitoringSettings.enabled ? "Automatique activée" : "Automatique désactivée"}</span>}/>
            {!projects.length ? <Empty icon={<FolderGit2 size={22}/>} title="Aucun projet enregistré" text="Ajoute d'abord un projet pour configurer ses contrôles."/> : <label className="monitor-project-picker">Projet
              <select value={monitoringProjectId} onChange={event => setMonitoringProjectId(event.target.value)}>
                {projects.map(project => <option key={project.id} value={project.id}>{project.name}</option>)}
              </select>
            </label>}
            <div className="monitoring-schedule-grid">
              <label className="monitoring-enabled-row"><input type="checkbox" checked={monitoringSettings.enabled} onChange={event => setMonitoringSettings({ ...monitoringSettings, enabled: event.target.checked })}/><span><strong>Activer les contrôles automatiques</strong><small>Sentinel vérifiera les URL aux deux horaires configurés tant que le backend reste démarré.</small></span></label>
              <label className="monitoring-time-field">Premier contrôle<input type="time" value={monitoringSettings.check_time_1} onChange={event => setMonitoringSettings({ ...monitoringSettings, check_time_1: event.target.value })}/></label>
              <label className="monitoring-time-field">Deuxième contrôle<input type="time" value={monitoringSettings.check_time_2} onChange={event => setMonitoringSettings({ ...monitoringSettings, check_time_2: event.target.value })}/></label>
              <div className="monitoring-schedule-actions"><button className="secondary-button" onClick={() => void saveURLMonitoringSettings()} disabled={!monitoringProjectId || monitoringSettingsSaving}><Check size={14}/>{monitoringSettingsSaving ? "Enregistrement…" : "Enregistrer les horaires"}</button><button className="primary-button" onClick={() => void runManualURLCheck()} disabled={!monitoringProjectId || !monitoringUrls.length || monitoringChecking}><Globe2 size={14} className={monitoringChecking ? "spin" : ""}/>{monitoringChecking ? "Vérification…" : "Tester maintenant"}</button></div>
            </div>
            <p className="monitoring-schedule-note">Fuseau horaire : {monitoringSettings.timezone}. Sentinel repère aussi les changements des fichiers sélectionnés et actualise l'inventaire automatiquement. Les URL locales, privées ou non-Web sont bloquées. Chaque contrôle est enregistré dans l'historique ; aucun fichier n'est modifié.</p>
          </section>
          <div className="url-monitor-layout">
          <section className="panel">
            <PanelTitle title="Fichiers à surveiller" subtitle="Sélectionne jusqu'à 1 000 fichiers dont Sentinel doit extraire les URL." action={<span className="read-only"><ShieldCheck size={13}/> Lecture seule</span>}/>
            {!projects.length ? <Empty icon={<FolderGit2 size={22}/>} title="Aucun projet enregistré" text="Ajoute d'abord un projet pour choisir ses fichiers."/> : <>
              <div className="monitor-file-toolbar"><div className="search-box"><Search size={15}/><input value={monitoringFileSearch} onChange={event => setMonitoringFileSearch(event.target.value)} placeholder="Rechercher un fichier…"/></div><span className="result-count">{monitoringSelectedPaths.length} sélectionné(s)</span></div>
              {monitoringLoading ? <div className="quiet-empty"><RefreshCw size={17} className="spin"/> Chargement des fichiers…</div> : <div className="url-file-list">
                {filteredMonitoringFiles.map(file => <label className="url-file-row" key={file.path}>
                  <input type="checkbox" checked={monitoringSelectedPaths.includes(file.path)} onChange={() => toggleMonitoringFile(file.path)}/>
                  <span className="url-file-name"><strong>{file.path}</strong><small>{file.extension} · {(file.size_bytes / 1024).toFixed(1)} Ko</small></span>
                </label>)}
                {!filteredMonitoringFiles.length && <div className="quiet-empty">{monitoringFiles.length ? "Aucun fichier ne correspond à cette recherche." : "Aucun fichier texte compatible trouvé dans ce projet."}</div>}
              </div>}
              <div className="monitor-actions"><button className="secondary-button" onClick={() => { setMonitoringSelectedPaths(monitoringFiles.slice(0, 1000).map(file => file.path)); setMonitoringMessage(monitoringFiles.length > 1000 ? "Limite de 1 000 fichiers : seuls les 1 000 premiers sont sélectionnés." : "Tous les fichiers affichés sont sélectionnés."); setMonitoringError(""); }} disabled={!monitoringFiles.length}>Tout sélectionner</button><button className="secondary-button" onClick={() => setMonitoringSelectedPaths([])} disabled={!monitoringSelectedPaths.length}>Tout désélectionner</button><button className="primary-button" onClick={() => void saveUrlMonitoringSelection()} disabled={monitoringSaving || monitoringLoading}><Check size={14}/>{monitoringSaving ? "Enregistrement…" : "Enregistrer la sélection"}</button></div>
            </>}
            {monitoringError && <div className="error-banner"><AlertTriangle size={15}/>{monitoringError}</div>}
            {monitoringMessage && <div className="info-note"><CircleCheck size={15}/><span>{monitoringMessage}</span></div>}
          </section>
          <section className="panel">
            <PanelTitle title="URL découvertes" subtitle="Chaque référence conserve son fichier et son numéro de ligne." action={<span className="result-count">{monitoringUrls.length} URL</span>}/>
            <div className="report-actions monitoring-report-actions">
              <button className="secondary-button" onClick={() => void exportMonitoringJson()} disabled={!monitoringProjectId || monitoringExporting || monitoringCopying || (!monitoringUrls.length && !monitoringHistory.length)}><Download size={14}/>{monitoringExporting ? "Préparation…" : "Exporter en JSON"}</button>
              <button className="secondary-button" onClick={() => void copyMonitoringForAI()} disabled={!monitoringProjectId || monitoringExporting || monitoringCopying || (!monitoringUrls.length && !monitoringHistory.length)}><Clipboard size={14}/>{monitoringCopying ? "Copie…" : "Copier pour une IA"}</button>
            </div>
            <div className="info-note"><ShieldCheck size={15}/><span>Les contrôles HTTP contactent les URL publiques enregistrées. Les cibles locales/privées sont bloquées ; les fichiers du projet restent en lecture seule.</span></div>
            <div className="monitor-actions monitor-refresh"><button className="secondary-button" onClick={() => void refreshUrlMonitoring()} disabled={!monitoringProjectId || monitoringRefreshing || monitoringLoading}><RefreshCw size={14} className={monitoringRefreshing ? "spin" : ""}/>{monitoringRefreshing ? "Actualisation…" : "Actualiser les URL des fichiers sélectionnés"}</button></div>
            {monitoringUrls.length ? <div className="url-results-list">{monitoringUrls.map((item, index) => <article className="url-result" key={item.id || `${item.file_path}-${item.line_number}-${index}`}><a href={item.url} target="_blank" rel="noreferrer">{item.url}</a><small><Code2 size={12}/>{item.file_path} · ligne {item.line_number}</small>{item.latest_status && <span className={`url-check-state ${item.latest_status}`}>{item.latest_status === "ok" ? "Accessible" : item.latest_status === "http_error" ? `Erreur HTTP ${item.latest_http_status_code ?? ""}` : item.latest_status === "blocked" ? "Cible bloquée" : item.latest_status === "timeout" ? "Délai dépassé" : item.latest_status === "redirect_error" ? "Redirection à examiner" : "Erreur réseau"}{item.last_checked_at ? ` · ${new Date(item.last_checked_at).toLocaleString("fr-FR")}` : ""}</span>}{item.latest_error && item.latest_status !== "ok" && <small className="url-check-error">{item.latest_error}</small>}</article>)}</div> : <Empty icon={<Globe2 size={22}/>} title="Aucune URL enregistrée" text="Sélectionne des fichiers, puis enregistre la sélection pour découvrir leurs URL."/>}
          </section>
          </div>
          <section className="panel monitoring-history-panel">
            <PanelTitle title="Historique des contrôles" subtitle="Dernières vérifications HTTP pour ce projet" action={<span className="result-count">{monitoringHistory.length} contrôle(s)</span>}/>
            {monitoringHistory.length ? <div className="monitor-history-list">{monitoringHistory.map(run => <article className="monitor-history-row" key={run.id}><div><strong>{run.triggered_by === "schedule" ? "Contrôle automatique" : "Contrôle manuel"}</strong><small>{new Date(run.started_at).toLocaleString("fr-FR")} · {run.status === "completed" ? "Terminé" : run.status === "empty" ? "Aucune URL" : run.status === "failed" ? "Échec" : "En cours"}</small>{run.error_message && <small className="url-check-error">{run.error_message}</small>}</div><span className={run.error_count ? "history-count warning" : "history-count"}>{run.checked_count} URL · {run.error_count} erreur(s)</span></article>)}</div> : <div className="quiet-empty"><Clock3 size={18}/><span>Aucun contrôle effectué pour le moment.</span></div>}
          </section>
        </>}

        {page === "activity" && <section className="panel page-panel"><PanelTitle title="Historique de session" subtitle="Les actions enregistrées depuis l'ouverture de Sentinel" action={<span className="result-count">{events.length} événement(s)</span>}/>{events.length ? <EventList events={events}/> : <Empty icon={<Activity size={23}/>} title="Le journal est encore vide" text="Ajoutez un projet ou lancez une analyse pour voir apparaître les premières opérations."/>}</section>}

        {page === "agent" && <div className="agent-layout"><section className="panel agent-main"><div className="agent-badge"><Bot size={23}/><span>AGENT SENTINEL</span><em>APERÇU</em></div><h2>Un agent qui travaille<br/>sous votre contrôle.</h2><p>À terme, Sentinel pourra analyser les problèmes, proposer des corrections, exécuter des tests et préparer des changements. Vous gardez la maîtrise des décisions.</p><div className="agent-steps"><div><span>01</span><strong>Observer</strong><small>Comprendre l'état du projet</small></div><ChevronRight size={15}/><div><span>02</span><strong>Proposer</strong><small>Présenter une solution</small></div><ChevronRight size={15}/><div><span>03</span><strong>Vérifier</strong><small>Tester avant validation</small></div></div><div className="info-note"><ShieldCheck size={16}/><span>Aucun modèle IA n'est actuellement connecté. Cette page présente les réglages et le fonctionnement prévu.</span></div></section>
          <section className="panel"><PanelTitle title="Niveau d'autonomie" subtitle="Préférence locale pour les futurs modules"/><div className="autonomy-options"><AutonomyOption value="manual" current={autonomy} onChange={setAutonomy} title="Manuel" desc="Sentinel observe. Tu déclenches chaque opération."/><AutonomyOption value="approval" current={autonomy} onChange={setAutonomy} title="Avec validation" desc="Sentinel prépare les actions et attend ton accord." recommended/><AutonomyOption value="auto" current={autonomy} onChange={setAutonomy} title="Autonome" desc="Autoriser les actions explicitement configurées."/></div><p className="setting-foot">Ce choix est enregistré sur cet appareil. Il ne déclenche aucune action automatique dans cette version.</p></section></div>}

        {page === "devices" && <div className="devices-layout">
          <section className="panel device-pair-panel">
            <div className="device-pair-copy"><div className="feature-icon"><Smartphone size={21}/></div><div className="eyebrow">ASSOCIATION SÉCURISÉE</div><h2>Connecter Sentinel Mobile</h2><p>Crée un QR code temporaire, scanne-le depuis ton téléphone, puis approuve la demande sur cet ordinateur.</p></div>
            {!mobilePairing ? <button className="primary-button" onClick={() => void createMobilePairing()} disabled={mobileActionBusy}><QrCode size={16}/>{mobileActionBusy ? "Création…" : "Créer un QR code"}</button> : <div className="pairing-live-grid">
              <div className="pairing-qr-wrap">{mobileQrImage ? <img src={mobileQrImage} alt="QR code d'association Sentinel Mobile"/> : <div className="pairing-qr-loading"><RefreshCw size={22} className="spin"/> Génération…</div>}</div>
              <div className="pairing-details"><span className="status-pill pending">QR code temporaire</span><strong>Valable 3 minutes</strong><small>Adresse réseau pour le téléphone</small><select value={mobileQrUrl} onChange={event => setMobileQrUrl(event.target.value)}>{mobilePairing.lan_addresses.map(item => <option key={item.url} value={item.url}>{item.host}</option>)}</select><code>{mobileQrUrl}</code><button className="secondary-button" onClick={() => { setMobilePairing(null); setMobileQrImage(""); setMobilePendingDevice(null); }}><X size={14}/> Annuler le QR code</button></div>
            </div>}
            {mobilePendingDevice && <div className="pending-device-card"><div className="pending-device-icon"><Smartphone size={18}/></div><div><strong>{mobilePendingDevice.name}</strong><small>Demande reçue · {mobilePendingDevice.platform}</small><small>Confirme que tu reconnais cet appareil.</small></div><div className="pending-actions"><button className="primary-button" disabled={mobileActionBusy} onClick={() => void approveMobileDevice()}><Check size={14}/> Approuver</button><button className="secondary-button" disabled={mobileActionBusy} onClick={() => void rejectMobileDevice()}><X size={14}/> Refuser</button></div></div>}
            {mobileMessage && <div className="success-banner"><CheckCircle2 size={15}/>{mobileMessage}</div>}
            {mobileError && <div className="error-banner"><AlertTriangle size={15}/>{mobileError}<button onClick={() => setMobileError("")}><X size={13}/></button></div>}
            <div className="pairing-security-note"><ShieldCheck size={16}/><span>Le QR code expire en 3 minutes et ne peut servir qu'une fois. L'accès n'est activé qu'après ton approbation. Utilise uniquement un réseau Wi-Fi privé de confiance ; la liaison locale V1 n'est pas chiffrée de bout en bout.</span></div>
            <p className="setting-foot">Pour autoriser le téléphone à joindre le PC, le backend doit être démarré sur le réseau local : <code>uvicorn sentinel_api.main:app --reload --host 0.0.0.0</code>. Le pare-feu Windows peut demander une autorisation réseau privé.</p>
          </section>
          <section className="panel paired-devices-panel"><PanelTitle title="Appareils associés" subtitle="Chaque téléphone dispose de son propre accès révocable" action={<span className="result-count">{mobileDevices.filter(device => device.status === "active").length} actif(s)</span>}/>
            {mobileDevices.length ? <div className="paired-device-list">{mobileDevices.map(device => <article className="paired-device-row" key={device.id}><span className="paired-device-icon"><Smartphone size={18}/></span><div><strong>{device.name}</strong><small>{device.platform} · associé le {device.approved_at ? new Date(device.approved_at).toLocaleString("fr-FR") : "en attente"}</small><small>{device.last_seen_at ? `Dernière activité : ${new Date(device.last_seen_at).toLocaleString("fr-FR")}` : device.status === "active" ? "Pas encore de connexion" : "Non actif"}</small></div><span className={`device-status ${device.status}`}>{device.status === "active" ? "Actif" : device.status === "revoked" ? "Révoqué" : device.status === "pending" ? "En attente" : "Refusé"}</span>{device.status === "active" && <button className="danger-icon-button" disabled={mobileActionBusy} onClick={() => void revokeMobileDevice(device)} title="Révoquer l'accès"><Shield size={15}/></button>}</article>)}</div> : <Empty icon={<Smartphone size={23}/>} title="Aucun appareil associé" text="Crée un QR code pour connecter ton premier téléphone."/>}
          </section>
        </div>}

        {page === "settings" && <div className="settings-layout"><section className="panel"><PanelTitle title="Apparence" subtitle="Adaptez Sentinel à votre environnement"/><div className="setting-row"><div><strong>Thème de l'interface</strong><small>Choisissez l'apparence de l'application.</small></div><div className="theme-options"><button className={theme === "system" ? "selected" : ""} onClick={() => setTheme("system")}><Command size={15}/> Système</button><button className={theme === "light" ? "selected" : ""} onClick={() => setTheme("light")}><Sun size={15}/> Clair</button><button className={theme === "dark" ? "selected" : ""} onClick={() => setTheme("dark")}><Moon size={15}/> Sombre</button></div></div></section>
          <section className="panel"><PanelTitle title="Connexion locale" subtitle="État des services Sentinel"/><SystemRow label="API" value={health ? "Connectée" : "Hors ligne"} state={health ? "ok" : "warn"}/><SystemRow label="Base de données" value={health?.database === "ok" ? "SQLite opérationnelle" : "Non vérifiée"} state={health?.database === "ok" ? "ok" : "warn"}/><div className="setting-row"><div><strong>Dernière vérification</strong><small>{lastRefresh ? lastRefresh.toLocaleString("fr-FR") : "Aucune vérification"}</small></div><button className="secondary-button" onClick={() => void refresh()}><RefreshCw size={14}/> Vérifier</button></div></section>
          <section className="panel"><PanelTitle title="Confidentialité et sécurité" subtitle="Principes de fonctionnement"/><FeatureRow icon={<ShieldCheck size={17}/>} title="Local-first" text="Les données des projets sont conservées dans la base locale."/><FeatureRow icon={<Shield size={17}/>} title="Analyse en lecture seule" text="Le scanner actuel inspecte la structure sans modifier les fichiers."/><FeatureRow icon={<SlidersHorizontal size={17}/>} title="Autonomie configurable" text="Les préférences sont enregistrées localement sur cet appareil."/></section>
          <div className="settings-meta"><span>Sentinel v0.1.0</span><span>Licence CC BY-NC-SA 4.0</span><a href="https://github.com/Noctrya72/Sentinel" target="_blank" rel="noreferrer">Dépôt GitHub <ArrowUpRight size={12}/></a></div></div>}
        <footer className="app-footer"><span>Sentinel <b>·</b> Local-first project guardian</span><span>{loading ? "Connexion aux services…" : health ? "Services de base joignables" : "En attente du backend local"}</span></footer>
      </div>
    </main>
    {showAdd && <div className="modal-backdrop" onMouseDown={e => { if (e.target === e.currentTarget) setShowAdd(false); }}><form className="modal" onSubmit={addProject}><div className="modal-title"><div><div className="eyebrow">ESPACE DE TRAVAIL</div><h2>Ajouter un projet</h2><p>Enregistrez un dossier local dans Sentinel.</p></div><button type="button" className="icon-button" onClick={() => setShowAdd(false)}><X size={17}/></button></div><label>Nom du projet<input value={name} onChange={e => setName(e.target.value)} placeholder="Ex. ALPÉLYS" required maxLength={120}/></label><label>Chemin du dossier local<input value={path} onChange={e => setPath(e.target.value)} placeholder="Ex. C:\\Projets\\ALPELYS" required/></label><label>Dépôt Git (facultatif)<input type="url" value={repositoryUrl} onChange={e => setRepositoryUrl(e.target.value)} placeholder="https://github.com/…"/></label>{error && <p className="form-error">{error}</p>}<div className="modal-actions"><button type="button" className="secondary-button" onClick={() => setShowAdd(false)}>Annuler</button><button className="primary-button" type="submit"><Plus size={15}/> Enregistrer le projet</button></div></form></div>}
  </div>;
}

function Stat({ icon, tone, label, value, foot }: { icon: React.ReactNode; tone: string; label: string; value: string; foot: string }) { return <article className="stat-card"><div className={`stat-icon ${tone}`}>{icon}</div><span>{label}</span><strong>{value}</strong><small>{foot}</small></article>; }
function PanelTitle({ title, subtitle, action }: { title: string; subtitle: string; action?: React.ReactNode }) { return <div className="panel-heading"><div><h2>{title}</h2><p>{subtitle}</p></div>{action}</div>; }
function Empty({ icon, title, text, action }: { icon: React.ReactNode; title: string; text: string; action?: React.ReactNode }) { return <div className="empty-state"><div className="empty-icon">{icon}</div><strong>{title}</strong><p>{text}</p>{action}</div>; }
function ProjectRow({ project, scanning, onScan, onDelete }: { project: Project; scanning: boolean; onScan: () => void; onDelete: () => void }) { return <div className="project-row"><div className="project-avatar"><FolderGit2 size={17}/></div><div className="project-info"><strong>{project.name}</strong><small>{project.path}</small></div>{project.repository_url && <a className="repo-link" href={project.repository_url} target="_blank" rel="noreferrer" title="Ouvrir le dépôt Git"><Globe2 size={14}/></a>}<button className="secondary-button scan-button" onClick={onScan} disabled={scanning}>{scanning ? <><RefreshCw size={13} className="spin"/> Analyse…</> : <><Radar size={13}/> Analyser</>}</button><button className="danger-icon-button" onClick={onDelete} title={`Supprimer ${project.name} de Sentinel`} aria-label={`Supprimer ${project.name} de Sentinel`}><Trash2 size={15}/></button></div>; }
function SystemRow({ label, value, state }: { label: string; value: string; state: "ok" | "warn" | "idle" }) { return <div className="system-row"><span><i className={`mini-dot ${state}`}/>{label}</span><strong className={state === "idle" ? "muted" : ""}>{value}</strong></div>; }
function EventList({ events }: { events: EventItem[] }) { return <div className="event-list">{events.map(event => <div className="event-row" key={event.id}><span className={`event-icon ${event.kind}`}>{event.kind === "success" ? <Check size={14}/> : event.kind === "warning" ? <AlertTriangle size={14}/> : <Activity size={14}/>}</span><div><strong>{event.title}</strong><small>{event.detail}</small></div><time>{event.time}</time></div>)}</div>; }
function Metric({ value, label }: { value: number; label: string }) { return <div className="metric"><strong>{value}</strong><span>{label}</span></div>; }
function FeatureRow({ icon, title, text }: { icon: React.ReactNode; title: string; text: string }) { return <div className="feature-row"><span>{icon}</span><div><strong>{title}</strong><small>{text}</small></div></div>; }
function AutonomyOption({ value, current, onChange, title, desc, recommended }: { value: string; current: string; onChange: (v: string) => void; title: string; desc: string; recommended?: boolean }) { return <button type="button" className={`autonomy-option ${current === value ? "chosen" : ""}`} onClick={() => onChange(value)}><span className="radio-dot"/><span className="autonomy-copy"><strong>{title}{recommended && <em>RECOMMANDÉ</em>}</strong><small>{desc}</small></span>{current === value && <Check size={16} className="chosen-check"/>}</button>; }
