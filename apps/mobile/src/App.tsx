import { useCallback, useEffect, useMemo, useState } from 'react';
import { Capacitor } from '@capacitor/core';
import {
  CapacitorBarcodeScanner,
  CapacitorBarcodeScannerCameraDirection,
  CapacitorBarcodeScannerScanOrientation,
  CapacitorBarcodeScannerTypeHint,
} from '@capacitor/barcode-scanner';
import { SecureStoragePlugin } from 'capacitor-secure-storage-plugin';
import {
  Activity, AlertCircle, ArrowLeft, ArrowRight, Check, CheckCircle2,
  ChevronRight, CircleHelp, Clock3, CloudOff, FileCode2, FolderKanban,
  Globe2, History, Home, LockKeyhole, LogOut, Monitor, QrCode,
  RefreshCw, ScanLine, Settings2, ShieldCheck, Smartphone, Wifi,
} from 'lucide-react';

type Credentials = {
  serverUrl: string;
  token: string;
  deviceId: string;
  deviceName: string;
  instanceId: string;
};
type Device = {
  id: string;
  name: string;
  platform: string;
  status: string;
  approved_at?: string | null;
  last_seen_at?: string | null;
};
type CheckRun = {
  id: string;
  status: string;
  triggered_by: string;
  checked_count: number;
  error_count: number;
  error_message?: string | null;
  started_at: string;
  completed_at?: string | null;
  status_counts?: Record<string, number>;
};
type URLResult = {
  file_path: string;
  line_number: number;
  url: string;
  status: string;
  http_status_code?: number | null;
  error_message?: string | null;
  duration_ms: number;
  checked_at: string;
};
type ProjectSummary = {
  id: string;
  name: string;
  monitoring: {
    enabled: boolean;
    check_time_1: string;
    check_time_2: string;
    timezone: string;
    url_count: number;
  };
  latest_run: CheckRun | null;
  latest_results: URLResult[];
  history?: CheckRun[];
};
type Dashboard = {
  instance_id: string;
  device: Device;
  projects: ProjectSummary[];
  read_only: boolean;
};
type PairingPayload = {
  type: 'sentinel-pairing';
  version: 1;
  server_url: string;
  session_id: string;
  code: string;
  instance_id: string;
  expires_at: string;
};
type Tab = 'home' | 'projects' | 'activity' | 'settings';

const CREDENTIAL_KEY = 'sentinel.mobile.credentials.v1';
const apiBase = (url: string) => url.replace(/\/+$/, '');

async function readCredentials(): Promise<Credentials | null> {
  try {
    if (Capacitor.isNativePlatform()) {
      const stored = await SecureStoragePlugin.get({ key: CREDENTIAL_KEY });
      return stored.value ? JSON.parse(stored.value) as Credentials : null;
    }
    const stored = sessionStorage.getItem(CREDENTIAL_KEY);
    return stored ? JSON.parse(stored) as Credentials : null;
  } catch {
    return null;
  }
}

async function saveCredentials(value: Credentials): Promise<void> {
  const serialized = JSON.stringify(value);
  if (Capacitor.isNativePlatform()) {
    await SecureStoragePlugin.set({ key: CREDENTIAL_KEY, value: serialized });
  } else {
    // Browser preview only. Production Android stores this in Android Keystore.
    sessionStorage.setItem(CREDENTIAL_KEY, serialized);
  }
}

async function clearCredentials(): Promise<void> {
  try {
    if (Capacitor.isNativePlatform()) await SecureStoragePlugin.remove({ key: CREDENTIAL_KEY });
    else sessionStorage.removeItem(CREDENTIAL_KEY);
  } catch {
    // Clear the visible app state even if the native secure store is unavailable.
  }
}

async function requestJson<T>(credentials: Credentials, path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${apiBase(credentials.serverUrl)}${path}`, {
    ...init,
    headers: {
      'Content-Type': 'application/json',
      'X-Sentinel-Device-Token': credentials.token,
      ...(init?.headers || {}),
    },
  });
  const payload = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(payload.detail || `Erreur API (${response.status}).`);
  return payload as T;
}

function parsePairingPayload(raw: string): PairingPayload {
  let value: unknown;
  try { value = JSON.parse(raw); } catch { throw new Error('Ce QR code ne contient pas une association Sentinel valide.'); }
  if (!value || typeof value !== 'object') throw new Error('QR code Sentinel invalide.');
  const payload = value as Partial<PairingPayload>;
  if (payload.type !== 'sentinel-pairing' || payload.version !== 1 || !payload.session_id || !payload.code || !payload.instance_id || !payload.server_url) {
    throw new Error('Ce QR code ne correspond pas au format Sentinel attendu.');
  }
  let server: URL;
  try { server = new URL(payload.server_url); } catch { throw new Error('Adresse du serveur invalide dans le QR code.'); }
  if (!['http:', 'https:'].includes(server.protocol) || server.username || server.password || server.search || server.hash) {
    throw new Error('Adresse de serveur non autorisée.');
  }
  if (server.protocol === 'http:') {
    const octets = server.hostname.split('.').map(part => /^\d+$/.test(part) ? Number(part) : -1);
    const isIpv4 = octets.length === 4 && octets.every(part => Number.isInteger(part) && part >= 0 && part <= 255);
    const isPrivateIpv4 = isIpv4 && (
      octets[0] === 10
      || (octets[0] === 172 && octets[1] >= 16 && octets[1] <= 31)
      || (octets[0] === 192 && octets[1] === 168)
    );
    if (!isPrivateIpv4) {
      throw new Error('En V1, une adresse HTTP doit être une adresse IPv4 privée du réseau local.');
    }
  }
  if (['localhost', '127.0.0.1', '::1'].includes(server.hostname.toLowerCase())) {
    throw new Error('Le QR code contient une adresse locale inaccessible depuis le téléphone.');
  }
  return payload as PairingPayload;
}

function formatDate(value?: string | null): string {
  if (!value) return 'Jamais';
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return 'Date inconnue';
  return new Intl.DateTimeFormat('fr-FR', { dateStyle: 'medium', timeStyle: 'short' }).format(date);
}

function statusLabel(status?: string | null, code?: number | null): string {
  if (!status) return 'Pas encore vérifié';
  if (status === 'ok') return 'Accessible';
  if (status === 'http_error') return code ? `HTTP ${code}` : 'Erreur HTTP';
  if (status === 'timeout') return 'Délai dépassé';
  if (status === 'network_error') return 'Erreur réseau';
  if (status === 'blocked') return 'Bloqué par Sentinel';
  if (status === 'redirect_error') return 'Redirection à examiner';
  return 'À examiner';
}

function statusTone(status?: string | null): string {
  if (status === 'ok' || status === 'completed') return 'good';
  if (status === 'http_error' || status === 'network_error' || status === 'timeout' || status === 'failed' || status === 'redirect_error') return 'danger';
  if (status === 'blocked' || status === 'pending') return 'warning';
  return 'neutral';
}

export default function App() {
  const [credentials, setCredentials] = useState<Credentials | null>(null);
  const [booting, setBooting] = useState(true);
  const [dashboard, setDashboard] = useState<Dashboard | null>(null);
  const [activeTab, setActiveTab] = useState<Tab>('home');
  const [selectedProject, setSelectedProject] = useState<ProjectSummary | null>(null);
  const [pairingText, setPairingText] = useState('');
  const [pairingBusy, setPairingBusy] = useState(false);
  const [pairingError, setPairingError] = useState('');
  const [connectionError, setConnectionError] = useState('');
  const [refreshing, setRefreshing] = useState(false);
  const [showPairHelp, setShowPairHelp] = useState(false);
  const [disconnecting, setDisconnecting] = useState(false);

  const isNative = Capacitor.isNativePlatform();
  const platform = Capacitor.getPlatform() === 'ios' ? 'ios' : isNative ? 'android' : 'web';

  const syncDashboard = useCallback(async (current: Credentials) => {
    const data = await requestJson<Dashboard>(current, '/api/mobile/dashboard');
    setDashboard(data);
    setConnectionError('');
    return data;
  }, []);

  useEffect(() => {
    let mounted = true;
    readCredentials().then(async value => {
      if (!mounted) return;
      setCredentials(value);
      if (value) {
        try {
          const data = await requestJson<Dashboard>(value, '/api/mobile/dashboard');
          if (mounted) setDashboard(data);
        } catch (error) {
          if (mounted) setConnectionError(error instanceof Error ? error.message : 'Connexion impossible.');
        }
      }
    }).finally(() => { if (mounted) setBooting(false); });
    return () => { mounted = false; };
  }, []);

  useEffect(() => {
    if (!credentials || !dashboard) return;
    const timer = window.setInterval(() => { void syncDashboard(credentials).catch(error => setConnectionError(error instanceof Error ? error.message : 'Synchronisation impossible.')); }, 30_000);
    return () => window.clearInterval(timer);
  }, [credentials, dashboard, syncDashboard]);

  const projects = dashboard?.projects ?? [];
  const projectCount = projects.length;
  const monitoredCount = projects.reduce((total, item) => total + item.monitoring.url_count, 0);
  const issueCount = projects.reduce((total, item) => total + (item.latest_run?.error_count ?? 0), 0);
  const recentRuns = useMemo(() => projects
    .filter(project => project.latest_run)
    .map(project => ({ project, run: project.latest_run! }))
    .sort((a, b) => new Date(b.run.started_at).getTime() - new Date(a.run.started_at).getTime()), [projects]);

  async function refreshNow() {
    if (!credentials) return;
    setRefreshing(true);
    try { await syncDashboard(credentials); }
    catch (error) { setConnectionError(error instanceof Error ? error.message : 'Actualisation impossible.'); }
    finally { setRefreshing(false); }
  }

  async function loadProject(project: ProjectSummary) {
    if (!credentials) return;
    try {
      const detail = await requestJson<ProjectSummary>(credentials, `/api/mobile/projects/${project.id}`);
      setSelectedProject(detail);
    } catch (error) {
      setConnectionError(error instanceof Error ? error.message : 'Impossible de charger le projet.');
    }
  }

  async function scanPairingQr() {
    setPairingError('');
    try {
      const result = await CapacitorBarcodeScanner.scanBarcode({
        hint: CapacitorBarcodeScannerTypeHint.QR_CODE,
        scanInstructions: 'Scanne le QR code affiché par Sentinel Desktop',
        scanButton: true,
        scanText: 'Scanner',
        cameraDirection: CapacitorBarcodeScannerCameraDirection.BACK,
        scanOrientation: CapacitorBarcodeScannerScanOrientation.PORTRAIT,
      });
      if (!result.ScanResult) return;
      setPairingText(result.ScanResult);
      await pairFromText(result.ScanResult);
    } catch (error) {
      setPairingError(error instanceof Error ? error.message : 'Impossible de lire le QR code.');
    }
  }

  async function pairFromText(raw: string) {
    setPairingBusy(true);
    setPairingError('');
    try {
      const payload = parsePairingPayload(raw.trim());
      const base = apiBase(payload.server_url);
      const claimResponse = await fetch(`${base}/api/mobile/pairing-claims`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          session_id: payload.session_id,
          code: payload.code,
          device_name: `${platform === 'ios' ? 'iPhone' : platform === 'android' ? 'Android' : 'Appareil web'} · Sentinel`,
          platform,
        }),
      });
      const claim = await claimResponse.json().catch(() => ({}));
      if (!claimResponse.ok) throw new Error(claim.detail || 'Sentinel Desktop a refusé la demande.');

      const started = Date.now();
      let issued: { status: string; token?: string; device?: Device; instance_id?: string; message?: string } | null = null;
      while (Date.now() - started < 180_000) {
        const statusResponse = await fetch(`${base}/api/mobile/pairing-claims/${claim.claim_id}/status`, {
          headers: { 'X-Sentinel-Claim-Secret': claim.claim_secret },
        });
        const state = await statusResponse.json().catch(() => ({}));
        if (!statusResponse.ok) throw new Error(state.detail || 'Impossible de vérifier l’association.');
        if (state.status === 'approved') { issued = state; break; }
        if (state.status === 'rejected') throw new Error('La demande a été refusée depuis Sentinel Desktop.');
        if (state.status === 'expired' || state.status === 'delivered') throw new Error(state.message || 'Le QR code a expiré. Recommence le scan.');
        await new Promise(resolve => window.setTimeout(resolve, 2_000));
      }
      if (!issued?.token || !issued.device) throw new Error('L’association n’a pas été validée à temps. Recommence le scan.');
      const next: Credentials = {
        serverUrl: base,
        token: issued.token,
        deviceId: issued.device.id,
        deviceName: issued.device.name,
        instanceId: issued.instance_id || payload.instance_id,
      };
      await saveCredentials(next);
      setCredentials(next);
      setPairingText('');
      setDashboard(null);
      setSelectedProject(null);
      setActiveTab('home');
      await syncDashboard(next);
    } catch (error) {
      setPairingError(error instanceof Error ? error.message : 'L’association a échoué.');
    } finally {
      setPairingBusy(false);
    }
  }

  async function disconnect() {
    if (!credentials) return;
    setDisconnecting(true);
    try {
      await requestJson<{ status: string }>(credentials, '/api/mobile/me/disconnect', { method: 'POST' });
    } catch {
      // Local credentials must still be removed if the desktop is offline.
    } finally {
      await clearCredentials();
      setCredentials(null);
      setDashboard(null);
      setSelectedProject(null);
      setDisconnecting(false);
      setActiveTab('home');
    }
  }

  if (booting) return <div className="boot-screen"><div className="brand-mark"><ShieldCheck size={26} /></div><strong>Sentinel</strong><span>Initialisation sécurisée…</span></div>;

  if (!credentials) {
    return (
      <main className="pair-shell">
        <div className="pair-glow pair-glow-one" /><div className="pair-glow pair-glow-two" />
        <div className="pair-top"><span className="brand-mark"><ShieldCheck size={23} /></span><span className="brand-word">SENTINEL <i>MOBILE</i></span><span className="secure-label"><LockKeyhole size={12} /> LOCAL-FIRST</span></div>
        <section className="pair-content">
          <div className="eyebrow"><span className="pulse-dot" /> COMPANION APP · V1</div>
          <h1>Vos projets.<br /><em>En sécurité.</em></h1>
          <p className="pair-intro">Connecte Sentinel Mobile à ton instance Sentinel sur ordinateur pour suivre tes projets, tes contrôles et les alertes importantes.</p>
          <div className="pair-card">
            <div className="pair-card-icon"><QrCode size={25} /></div>
            <div className="pair-card-copy"><strong>Associer un ordinateur</strong><span>Le QR code est généré dans Sentinel Desktop et expire après 3 minutes.</span></div>
            <button className="scan-button" disabled={pairingBusy} onClick={() => void scanPairingQr()}>
              {pairingBusy ? <RefreshCw size={18} className="spin" /> : <ScanLine size={18} />}
              <span>{pairingBusy ? 'Association…' : 'Scanner'}</span>
            </button>
          </div>
          <div className="manual-entry">
            <div className="manual-heading"><span>Autre méthode</span><button onClick={() => setShowPairHelp(v => !v)}><CircleHelp size={14} /> Aide</button></div>
            <textarea value={pairingText} onChange={event => setPairingText(event.target.value)} placeholder="Colle ici le contenu du QR code Sentinel…" rows={3} />
            <button className="button-secondary full-width" disabled={!pairingText.trim() || pairingBusy} onClick={() => void pairFromText(pairingText)}>
              Associer avec le code <ArrowRight size={16} />
            </button>
            {showPairHelp && <div className="help-box">Dans Sentinel Desktop, ouvre <b>Appareils mobiles</b>, crée un QR code, puis scanne-le ici. Les deux appareils doivent être sur le même Wi-Fi privé.</div>}
          </div>
          {pairingError && <div className="error-box"><AlertCircle size={16} />{pairingError}</div>}
          <div className="pair-safety"><ShieldCheck size={16} /><span>Chaque appareil doit être approuvé sur l'ordinateur. Tu peux le révoquer à tout moment.</span></div>
        </section>
        <footer className="pair-footer">SENTINEL · PRIVATE PROJECT GUARDIAN <span>V 0.1.0</span></footer>
      </main>
    );
  }

  if (!dashboard && connectionError) {
    return <main className="offline-shell"><div className="brand-mark"><ShieldCheck size={24} /></div><CloudOff size={34} /><h1>Sentinel est hors ligne</h1><p>{connectionError}</p><p className="muted">Vérifie que Sentinel Desktop est démarré et que ton téléphone est sur le même réseau Wi-Fi.</p><button className="button-primary" onClick={() => void refreshNow()}><RefreshCw size={16} /> Réessayer</button><button className="text-button" onClick={() => void disconnect()}>Dissocier cet appareil</button></main>;
  }

  if (!dashboard) return <div className="boot-screen"><RefreshCw className="spin" size={26} /><span>Connexion à Sentinel…</span></div>;

  if (selectedProject) {
    return (
      <main className="mobile-shell">
        <header className="mobile-header detail-header"><button className="back-button" onClick={() => setSelectedProject(null)}><ArrowLeft size={18} /></button><div className="header-copy"><span className="eyebrow">PROJET</span><strong>{selectedProject.name}</strong></div><button className="round-icon" onClick={() => void loadProject(selectedProject)}><RefreshCw size={17} /></button></header>
        <section className="mobile-content">
          <div className="project-hero-card">
            <div className="project-hero-top"><span className="project-symbol"><FolderKanban size={20} /></span><span className={`status-pill ${selectedProject.monitoring.enabled ? 'good' : 'neutral'}`}>{selectedProject.monitoring.enabled ? 'Surveillance active' : 'Surveillance inactive'}</span></div>
            <h1>{selectedProject.name}</h1>
            <p>{selectedProject.monitoring.url_count} URL surveillées · {selectedProject.monitoring.timezone}</p>
            <div className="schedule-strip"><span><Clock3 size={14} /> {selectedProject.monitoring.check_time_1}</span><i /><span>{selectedProject.monitoring.check_time_2}</span></div>
          </div>
          <div className="section-heading"><div><span className="eyebrow">DERNIÈRE EXÉCUTION</span><h2>Résultat du contrôle</h2></div><span className={`status-pill ${selectedProject.latest_run ? statusTone(selectedProject.latest_run.error_count ? 'http_error' : 'ok') : 'neutral'}`}>{selectedProject.latest_run ? `${selectedProject.latest_run.error_count} anomalie(s)` : 'Aucun contrôle'}</span></div>
          <div className="detail-stats"><div><strong>{selectedProject.latest_run?.checked_count ?? 0}</strong><span>URL testées</span></div><div><strong>{selectedProject.latest_run?.error_count ?? 0}</strong><span>À examiner</span></div><div><strong>{selectedProject.monitoring.url_count}</strong><span>Surveillées</span></div></div>
          <div className="muted-line">Dernier contrôle : {formatDate(selectedProject.latest_run?.completed_at || selectedProject.latest_run?.started_at)}</div>
          <div className="section-heading compact"><div><span className="eyebrow">OBSERVATIONS</span><h2>Résultats récents</h2></div></div>
          {selectedProject.latest_results.length ? <div className="result-stack">{selectedProject.latest_results.map((item, index) => <article className="result-card" key={`${item.file_path}-${item.line_number}-${index}`}><div className="result-top"><span className={`status-dot ${statusTone(item.status)}`} /><strong>{statusLabel(item.status, item.http_status_code)}</strong><small>{item.duration_ms} ms</small></div><code>{item.url}</code><span className="result-source"><FileCode2 size={12} /> {item.file_path} · ligne {item.line_number}</span>{item.error_message && <p>{item.error_message}</p>}</article>)}</div> : <div className="empty-card"><CheckCircle2 size={22} /><strong>Aucun résultat à afficher</strong><span>Lance un contrôle depuis Sentinel Desktop pour alimenter cet historique.</span></div>}
          <div className="section-heading compact"><div><span className="eyebrow">TRAÇABILITÉ</span><h2>Historique</h2></div></div>
          <div className="history-stack">{(selectedProject.history || []).map(run => <div className="history-row" key={run.id}><span className={`history-icon ${statusTone(run.error_count ? 'http_error' : 'ok')}`}><History size={16} /></span><div><strong>{run.triggered_by === 'manual' ? 'Contrôle manuel' : 'Contrôle planifié'}</strong><small>{formatDate(run.started_at)}</small></div><span className="history-result">{run.checked_count} testées · {run.error_count} anomalie(s)</span></div>)}</div>
        </section>
        <MobileNav active="projects" onChange={tab => { setSelectedProject(null); setActiveTab(tab); }} />
      </main>
    );
  }

  return (
    <main className="mobile-shell">
      <header className="mobile-header">
        <div className="brand-block"><span className="brand-mark"><ShieldCheck size={21} /></span><div><strong>Sentinel</strong><small>PROJECT GUARDIAN</small></div></div>
        <div className="header-actions"><span className="online-indicator"><i /> Connecté</span><button className="round-icon" onClick={() => void refreshNow()} aria-label="Actualiser" disabled={refreshing}>{refreshing ? <RefreshCw size={17} className="spin" /> : <RefreshCw size={17} />}</button></div>
      </header>
      {connectionError && <div className="inline-warning"><AlertCircle size={15} />{connectionError}</div>}
      {activeTab === 'home' && <section className="mobile-content">
        <div className="welcome-card"><div><span className="eyebrow">CENTRE DE CONTRÔLE</span><h1>Tout est<br /><em>sous contrôle.</em></h1><p>{dashboard.device.name} est associé à cette instance Sentinel.</p></div><div className="welcome-art"><div className="orbit orbit-a"/><div className="orbit orbit-b"/><ShieldCheck size={39} /></div></div>
        <div className="summary-grid"><SummaryCard icon={<FolderKanban size={17} />} value={String(projectCount)} label="Projets"/><SummaryCard icon={<Globe2 size={17} />} value={String(monitoredCount)} label="URL suivies"/><SummaryCard icon={<AlertCircle size={17} />} value={String(issueCount)} label="Anomalies récentes" tone={issueCount ? 'warning' : 'good'}/></div>
        <div className="section-heading"><div><span className="eyebrow">VOS ESPACES</span><h2>Projets surveillés</h2></div><span className="counter-chip">{projectCount}</span></div>
        {projects.length ? <div className="project-stack">{projects.map(project => <ProjectCard key={project.id} project={project} onClick={() => void loadProject(project)} />)}</div> : <div className="empty-card"><FolderKanban size={24} /><strong>Aucun projet enregistré</strong><span>Ajoute un projet dans Sentinel Desktop pour le retrouver ici.</span></div>}
        <div className="section-heading"><div><span className="eyebrow">ACTIVITÉ</span><h2>Derniers contrôles</h2></div><button className="inline-link" onClick={() => setActiveTab('activity')}>Tout voir <ChevronRight size={14}/></button></div>
        {recentRuns.length ? <div className="activity-stack">{recentRuns.slice(0, 4).map(({ project, run }) => <div className="activity-row" key={run.id}><span className={`activity-icon ${statusTone(run.error_count ? 'http_error' : 'ok')}`}><Activity size={16} /></span><div><strong>{project.name}</strong><small>{run.checked_count} URL vérifiées · {formatDate(run.started_at)}</small></div><span className={`activity-count ${run.error_count ? 'warning' : 'good'}`}>{run.error_count}</span></div>)}</div> : <div className="quiet-empty"><Clock3 size={17} /> Aucun contrôle enregistré pour le moment.</div>}
      </section>}
      {activeTab === 'projects' && <section className="mobile-content"><div className="page-title"><span className="eyebrow">ESPACE DE TRAVAIL</span><h1>Mes projets</h1><p>Un aperçu de leur surveillance et de leur état.</p></div>{projects.length ? <div className="project-stack">{projects.map(project => <ProjectCard key={project.id} project={project} onClick={() => void loadProject(project)} />)}</div> : <div className="empty-card"><FolderKanban size={24}/><strong>Aucun projet</strong><span>Ajoute un projet depuis ton ordinateur.</span></div>}</section>}
      {activeTab === 'activity' && <section className="mobile-content"><div className="page-title"><span className="eyebrow">TRAÇABILITÉ</span><h1>Activité</h1><p>Les dernières vérifications de tes projets.</p></div>{recentRuns.length ? <div className="activity-stack">{recentRuns.map(({ project, run }) => <div className="activity-row activity-row-large" key={run.id}><span className={`activity-icon ${statusTone(run.error_count ? 'http_error' : 'ok')}`}><Activity size={16}/></span><div><strong>{project.name}</strong><small>{run.triggered_by === 'manual' ? 'Contrôle manuel' : 'Contrôle planifié'} · {formatDate(run.started_at)}</small><small>{run.checked_count} URL testées · {run.error_count} anomalie(s)</small></div><span className={`activity-count ${run.error_count ? 'warning' : 'good'}`}>{run.error_count}</span></div>)}</div> : <div className="empty-card"><History size={24}/><strong>Pas encore d'activité</strong><span>Les contrôles apparaîtront ici.</span></div>}</section>}
      {activeTab === 'settings' && <section className="mobile-content"><div className="page-title"><span className="eyebrow">COMPTE ET APPAREIL</span><h1>Paramètres</h1><p>Gère la connexion à ton instance Sentinel.</p></div><div className="settings-device-card"><span className="device-avatar"><Smartphone size={22}/></span><div><strong>{dashboard.device.name}</strong><small>Appareil associé · {dashboard.device.platform}</small><small>Instance {dashboard.instance_id.slice(0, 8)}</small></div><span className="status-pill good">Actif</span></div><div className="settings-info-card"><div><LockKeyhole size={17}/><span>Identifiants locaux protégés</span><Check size={15}/></div><p>Sur Android, le jeton de cet appareil est conservé dans le stockage sécurisé natif du téléphone.</p><div><Wifi size={17}/><span>Connexion au réseau local</span><Check size={15}/></div><p>Cette V1 fonctionne avec Sentinel Desktop sur le même réseau Wi-Fi privé.</p><div><Monitor size={17}/><span>Instance connectée</span><small>{credentials.serverUrl}</small></div></div><button className="danger-action" onClick={() => void disconnect()} disabled={disconnecting}><LogOut size={17}/>{disconnecting ? 'Dissociation…' : 'Dissocier cet appareil'}</button><p className="setting-footnote">La révocation peut aussi être effectuée depuis Sentinel Desktop, dans Appareils mobiles.</p></section>}
      <MobileNav active={activeTab} onChange={setActiveTab} />
    </main>
  );
}

function SummaryCard({ icon, value, label, tone }: { icon: React.ReactNode; value: string; label: string; tone?: 'warning' | 'good' }) {
  return <article className={`summary-card ${tone || ''}`}><span>{icon}</span><strong>{value}</strong><small>{label}</small></article>;
}

function ProjectCard({ project, onClick }: { project: ProjectSummary; onClick: () => void }) {
  const errorCount = project.latest_run?.error_count ?? 0;
  const state = project.latest_run ? (errorCount ? 'warning' : 'good') : 'neutral';
  return <button className="project-card" onClick={onClick}><span className="project-avatar"><FolderKanban size={18}/></span><span className="project-card-copy"><strong>{project.name}</strong><small>{project.monitoring.url_count} URL · {project.monitoring.enabled ? `Contrôles ${project.monitoring.check_time_1} / ${project.monitoring.check_time_2}` : 'Surveillance inactive'}</small><small>{project.latest_run ? `Dernier contrôle ${formatDate(project.latest_run.started_at)}` : 'Aucun contrôle pour le moment'}</small></span><span className={`project-state ${state}`}>{project.latest_run ? errorCount ? `${errorCount} alertes` : 'Stable' : 'En attente'}</span><ChevronRight size={16}/></button>;
}

function MobileNav({ active, onChange }: { active: Tab; onChange: (tab: Tab) => void }) {
  const items: { id: Tab; label: string; icon: typeof Home }[] = [
    { id: 'home', label: 'Accueil', icon: Home },
    { id: 'projects', label: 'Projets', icon: FolderKanban },
    { id: 'activity', label: 'Activité', icon: Activity },
    { id: 'settings', label: 'Réglages', icon: Settings2 },
  ];
  return <nav className="mobile-nav">{items.map(item => { const Icon = item.icon; return <button key={item.id} className={active === item.id ? 'active' : ''} onClick={() => onChange(item.id)}><Icon size={19}/><span>{item.label}</span></button>; })}</nav>;
}
