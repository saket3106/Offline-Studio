import {commandMatches,commandActionKey,usedMemorySources,formatModelName} from "./uiLogic.js";
import { onDismiss } from "./dialogDismiss.js";
import {applyLocalDisplay,readUI,useUIState,writeUI} from "./uiState.js";
import {PanelResizeHandle} from "./upgrade.jsx";
import {DETAIL_LEVELS} from "./Intelligence.jsx";
import React, { useState, useEffect, useLayoutEffect, useRef, useMemo, useCallback } from 'react';
import { Dialog } from '@base-ui/react/dialog';
import { boundedNumber, measuredGiB, recentStudioImages } from './presentation.js';
import { plainError } from './errorCard.jsx';
import { AgentExecutionTraceView } from './agent.jsx';
import { permissionFooter } from "./agentLogic.js";
import { Menu } from '@base-ui/react/menu';
import { ThemedSelect } from './controls.jsx';
import {
  Lock,
  LockOpen,
  Dices,
  Search,
  X,
  ChevronRight,
  FileText,
  Cpu,
  Mic,
  ShieldCheck,
  PanelRightClose,
  ArrowUpRight,
  SlidersHorizontal,
  MoreHorizontal,
  Sparkles,
  PowerOff,
  Check,
  Image as ImageIcon,
  MessageSquare,
  SquarePen,
  FolderOpen,
  Clipboard,
  BookOpen,
  Library,
  Palette,
  Settings as SettingsIcon,
  Bot,
  Bookmark,
  Keyboard,
  Wrench,
  Layers,
  CornerDownLeft,
  Info
} from 'lucide-react';

export function WorkspaceMenu({ label, items, className = "icon-button" }) {
  return (
    <Menu.Root>
      <Menu.Trigger aria-label={label} className={className} title={label}>
        <MoreHorizontal size={18}/>
      </Menu.Trigger>
      <Menu.Portal>
        <Menu.Positioner align="end" className="action-menu-positioner" collisionPadding={8} side="bottom" sideOffset={6}>
          <Menu.Popup aria-label={label} className="action-menu-popup">
            {items.map(item => (
              <Menu.Item key={item.id || item.label} data-action={item.id} disabled={item.disabled} onClick={item.run}>
                {item.Icon && <item.Icon size={15} />}
                <span>{item.label}</span>
                {item.hint && <kbd>{item.hint}</kbd>}
              </Menu.Item>
            ))}
          </Menu.Popup>
        </Menu.Positioner>
      </Menu.Portal>
    </Menu.Root>
  );
}

export const PresentationContext = React.createContext({
  ui_code_wrap: false,
  ui_message_details: "minimal",
  ui_reasoning_summary: "collapsed"
});

export const PRESENTATION_DEFAULTS = {
  theme: 'dark',
  ui_status_bar: 'shown',
  ui_accent: 'neutral',
  ui_density: 'comfortable',
  ui_chat_font_size: 15,
  ui_content_width: 860,
  ui_sidebar: 'expanded',
  ui_inspector: 'contextual',
  ui_motion: 'system',
  ui_message_details: 'minimal',
  ui_code_wrap: false,
  ui_reasoning_summary: 'collapsed',
  ui_user_name: '',
  ui_font: '',
  ui_chat_font: '',
  ui_code_font_size: 13,
  ui_welcome: 'unknown' // until the saved value is read; only "pending" opens the welcome
};

const fontFamily = name => `"${String(name).replace(/["\\;{}]/g, '')}"`;

export function applyPresentationToDOM(preferences = PRESENTATION_DEFAULTS) {
  if (typeof document === 'undefined') return;
  const r = document.documentElement;
  const width = boundedNumber(preferences.ui_content_width, 860, 640, 1120);
  const fontSize = boundedNumber(preferences.ui_chat_font_size, 15, 13, 20);
  r.style.setProperty('--content-width', `${width}px`);
  r.style.setProperty('--composer-width', `${width}px`);
  r.style.setProperty('--reading-size', `${fontSize}px`);
  r.style.setProperty('--code-size', `${boundedNumber(preferences.ui_code_font_size, 13, 11, 18)}px`);
  // Fonts: empty means the bundled Inter. Names are validated by the backend; quotes are stripped again here.
  const fallback = '"Inter Variable", "Segoe UI Variable Text", "Segoe UI", system-ui, sans-serif';
  if (preferences.ui_font) r.style.setProperty('--font-sans', `${fontFamily(preferences.ui_font)}, ${fallback}`, 'important');
  else r.style.removeProperty('--font-sans');
  if (preferences.ui_chat_font) r.style.setProperty('--font-chat', `${fontFamily(preferences.ui_chat_font)}, ${fallback}`);
  else r.style.removeProperty('--font-chat');
  if (preferences.theme === 'light' || preferences.theme === 'dark') {
    r.dataset.theme = preferences.theme;
    try { localStorage.setItem('offline-gpt-theme', preferences.theme); } catch {}
  }
  applyLocalDisplay();
  for (const key of ['accent', 'density', 'motion', 'message_details', 'code_wrap']) {
    const camelKey = key.replace(/_([a-z])/g, (_, v) => v.toUpperCase());
    r.dataset[camelKey] = String(preferences['ui_' + key] ?? PRESENTATION_DEFAULTS['ui_' + key]);
  }
}

export function preferenceRequest(bridge, method, ...args) {
  return new Promise((resolve, reject) => {
    if (!bridge?.[method]) return reject(new Error('Appearance settings require a matching desktop backend.'));
    const timer = setTimeout(() => reject(new Error('Appearance connection timed out.')), 8000);
    try {
      bridge[method](...args, raw => {
        clearTimeout(timer);
        try {
          const result = JSON.parse(raw);
          if (!result.ok) throw new Error(result.error || 'Appearance could not be saved.');
          resolve(result.preferences);
        } catch (e) { reject(e); }
      });
    } catch (e) { clearTimeout(timer); reject(e); }
  });
}

export function usePresentation(bridge) {
  const [preferences, setPreferences] = useState(PRESENTATION_DEFAULTS);
  useEffect(() => {
    let alive = true;
    preferenceRequest(bridge, 'getAppearancePreferences')
      .then(p => { if (alive && p) setPreferences({ ...PRESENTATION_DEFAULTS, ...p }); })
      .catch(() => {});
    const receive = raw => {
      try {
        const e = JSON.parse(raw);
        if (alive && e.type === 'appearancePreferences' && e.preferences) {
          setPreferences({ ...PRESENTATION_DEFAULTS, ...e.preferences });
        }
      } catch {}
    };
    bridge?.event?.connect(receive);
    return () => { alive = false; try { bridge?.event?.disconnect(receive); } catch {} };
  }, [bridge]);

  useEffect(() => { applyPresentationToDOM(preferences); }, [preferences]);
  return preferences;
}

// One row per setting: what it is on the left, a single control on the right.
function PrefRow({ label, hint, children, stacked = false }) {
  return <div className={stacked ? 'pref-row is-stacked' : 'pref-row'}><div className="pref-text"><span className="pref-label">{label}</span>{hint && <small>{hint}</small>}</div><div className="pref-control">{children}</div></div>;
}
function PrefSegment({ label, value, options, onChange }) {
  return <div className="pref-segment" role="radiogroup" aria-label={label}>
    {options.map(([v, text]) => <button key={v} type="button" role="radio" aria-checked={value === v} className={value === v ? 'is-active' : ''} onClick={() => onChange(v)}>{text}</button>)}
  </div>;
}
function PrefInput({ label, value, placeholder, maxLength = 40, onChange }) {
  return <input className="pref-input" type="text" aria-label={label} value={value || ''} placeholder={placeholder} maxLength={maxLength} onChange={e => onChange(e.target.value)} />;
}
function PrefSwitch({ label, checked, onChange }) {
  return <button type="button" role="switch" aria-label={label} aria-checked={!!checked} className={`pref-switch${checked ? ' is-on' : ''}`} onClick={() => onChange(!checked)}><span /></button>;
}
function PrefSlider({ label, value, min, max, step, unit, onChange }) {
  const fill = `${Math.round(((value - min) / Math.max(1, max - min)) * 100)}%`;
  return <span className="pref-slider"><input aria-label={label} type="range" min={min} max={max} step={step} value={value} style={{ '--fill': fill }} onChange={e => onChange(Number(e.target.value))} /><output>{value}{unit}</output></span>;
}

// Accent colour: a small swatch row. "neutral" keeps the monochrome look; "sage" (saved before 2026-11-28) shows as green.
export const ACCENTS = [['neutral', 'Default'], ['blue', 'Blue'], ['green', 'Green'], ['yellow', 'Yellow'], ['orange', 'Orange'], ['pink', 'Pink'], ['purple', 'Purple'], ['red', 'Red']];
export function AccentSwatches({ value, onChange }) {
  const current = value === 'sage' ? 'green' : (value || 'neutral');
  return <div className="accent-swatches" role="radiogroup" aria-label="Accent colour"
    onKeyDown={e => {
      const step = e.key === 'ArrowRight' || e.key === 'ArrowDown' ? 1 : e.key === 'ArrowLeft' || e.key === 'ArrowUp' ? -1 : 0;
      if (!step) return;
      e.preventDefault();
      const at = Math.max(0, ACCENTS.findIndex(([v]) => v === current)), next = ACCENTS[(at + step + ACCENTS.length) % ACCENTS.length][0];
      onChange(next); e.currentTarget.querySelector(`[data-value="${next}"]`)?.focus();
    }}>
    {ACCENTS.map(([v, name]) => <button key={v} type="button" role="radio" aria-checked={current === v} aria-label={name} title={name} data-value={v} tabIndex={current === v ? 0 : -1}
      className={current === v ? 'accent-swatch is-active' : 'accent-swatch'} onClick={() => onChange(v)}><span data-accent-swatch={v} /></button>)}
  </div>;
}

// Installed fonts for the font menus; the bundled Inter is always the first choice.
export function useSystemFonts(bridge) {
  const [fonts, setFonts] = useState([]);
  useEffect(() => {
    let alive = true;
    if (!bridge?.listSystemFonts) return undefined;
    try {
      bridge.listSystemFonts(raw => { try { const r = JSON.parse(raw); if (alive && Array.isArray(r.fonts)) setFonts(r.fonts.filter(f => typeof f === 'string' && f)); } catch {} });
    } catch {}
    return () => { alive = false; };
  }, [bridge]);
  return fonts;
}
export function fontOptions(fonts, current, firstLabel) {
  const names = [...new Set([...fonts, ...(current ? [current] : [])])].filter(f => f !== 'Inter' && f !== 'Inter Variable');
  return [['', firstLabel], ...names.map(f => [f, f])];
}
const fontPreview = key => (key ? { fontFamily: `${fontFamily(key)}, system-ui` } : undefined);

export function AppearancePreferences({ bridge, onSaved, themeControl = null }) {
  const fonts = useSystemFonts(bridge);
  const [draft, setDraft] = useState(PRESENTATION_DEFAULTS);
  const [saved, setSaved] = useState(null);
  const [status, setStatus] = useState('');
  const [error, setError] = useState('');
  const [pending, setPending] = useState(true);
  const [zoom, setZoom] = useState(() => readUI('zoom', 1));
  const [developer, setDeveloper] = useState(() => readUI('developer', false));
  const alive = useRef(true);
  const savedRef = useRef(null);

  useEffect(() => {
    alive.current = true;
    setPending(true);
    preferenceRequest(bridge, 'getAppearancePreferences')
      .then(p => {
        if (alive.current && p) {
          const merged = { ...PRESENTATION_DEFAULTS, ...p };
          setDraft(merged); setSaved(merged); savedRef.current = merged;
        }
      })
      .catch(e => alive.current && setError(e.message))
      .finally(() => alive.current && setPending(false));
    return () => { alive.current = false; if (savedRef.current && !dirtyRef.current) applyPresentationToDOM(savedRef.current); };
  }, [bridge]);

  const apply = async reset => {
    setPending(true); setError('');
    try {
      const { theme: _theme, ...values } = draft;
      const p = await preferenceRequest(bridge, reset ? 'resetAppearancePreferences' : 'saveAppearancePreferences', ...(reset ? [] : [JSON.stringify(values)]));
      if (alive.current && p) {
        const merged = { ...PRESENTATION_DEFAULTS, ...p };
        setDraft(merged); setSaved(merged); savedRef.current = merged; applyPresentationToDOM(merged); onSaved?.(merged);
        if (reset) {
          writeUI('zoom', 1); writeUI('developer', false); setZoom(1); setDeveloper(false); applyLocalDisplay();
          setStatus('Appearance reset.');
        } else setStatus('Saved.');
      }
    } catch (e) { if (alive.current) setError(e.message); }
    finally { if (alive.current) setPending(false); }
  };

  const update = (k, v) => {
    setDraft(d => {
      const next = { ...d, [k]: v };
      applyPresentationToDOM(next);
      return next;
    });
  };
  // Zoom and developer details are saved on this computer only.
  const local = (k, v, set) => { writeUI(k, v); set(v); applyLocalDisplay(); };

  const dirty = saved ? JSON.stringify(saved) !== JSON.stringify(draft) : false;
  // Closing the page inside the auto-save delay keeps the change: flush it instead of reverting.
  const dirtyRef = useRef(false), draftRef = useRef(draft); dirtyRef.current = dirty; draftRef.current = draft;
  useEffect(() => () => { if (dirtyRef.current) { const { theme: _theme, ...values } = draftRef.current; Promise.resolve(preferenceRequest(bridge, 'saveAppearancePreferences', JSON.stringify(values))).catch(() => {}); } }, [bridge]);
  // Auto-save shortly after the last change (theme saves itself).
  const applyRef = useRef(apply); applyRef.current = apply;
  useEffect(() => {
    if (!dirty || pending) return;
    const timer = setTimeout(() => applyRef.current(false), 600);
    return () => clearTimeout(timer);
  }, [draft, dirty, pending]);

  return (
    <section className="appearance-workbench" aria-label="Appearance">
      <fieldset disabled={!saved} className="pref-list">
        <h3 className="pref-group">Display</h3>
        {themeControl && <PrefRow label="Theme" stacked>{themeControl}</PrefRow>}
        <PrefRow label="Accent colour" hint="Switches, sliders, links and the send button.">
          <AccentSwatches value={draft.ui_accent} onChange={v => update('ui_accent', v)} />
        </PrefRow>
        <PrefRow label="Zoom" hint="Size of the whole interface.">
          <PrefSlider label="Zoom" value={Math.round(zoom * 100)} min={80} max={150} step={5} unit="%" onChange={v => local('zoom', v / 100, setZoom)} />
        </PrefRow>
        <PrefRow label="Density" hint="Spacing between controls and rows.">
          <PrefSegment label="Density" value={draft.ui_density} options={[['comfortable', 'Comfortable'], ['compact', 'Compact']]} onChange={v => update('ui_density', v)} />
        </PrefRow>
        <PrefRow label="Reduce motion" hint="Turn off nonessential animation.">
          <PrefSwitch label="Reduce motion" checked={draft.ui_motion === 'reduced'} onChange={on => update('ui_motion', on ? 'reduced' : 'system')} />
        </PrefRow>

        <h3 className="pref-group">Fonts</h3>
        <PrefRow label="Interface font" hint="Menus, buttons and the sidebar.">
          <ThemedSelect className="pref-select" label="Interface font" value={draft.ui_font || ''} options={fontOptions(fonts, draft.ui_font, 'Inter (default)')} itemStyle={fontPreview} onChange={v => update('ui_font', v)} />
        </PrefRow>
        <PrefRow label="Chat font" hint="Your messages and the answers.">
          <ThemedSelect className="pref-select" label="Chat font" value={draft.ui_chat_font || ''} options={fontOptions(fonts, draft.ui_chat_font, 'Same as interface')} itemStyle={fontPreview} onChange={v => update('ui_chat_font', v)} />
        </PrefRow>
        <PrefRow label="Code text size" hint="Code blocks in answers.">
          <PrefSlider label="Code text size" value={draft.ui_code_font_size || 13} min={11} max={18} step={1} unit=" px" onChange={v => update('ui_code_font_size', v)} />
        </PrefRow>

        <h3 className="pref-group">Chat</h3>
        <PrefRow label="Your name" hint="Used in the greeting on a new chat.">
          <PrefInput label="Your name" value={draft.ui_user_name} placeholder="Optional" onChange={v => update('ui_user_name', v)} />
        </PrefRow>
        <PrefRow label="Text size" hint="Messages and answers.">
          <PrefSlider label="Text size" value={draft.ui_chat_font_size} min={13} max={20} step={1} unit=" px" onChange={v => update('ui_chat_font_size', v)} />
        </PrefRow>
        <PrefRow label="Message width" hint="How wide the conversation can grow.">
          <PrefSlider label="Message width" value={draft.ui_content_width} min={640} max={1120} step={20} unit=" px" onChange={v => update('ui_content_width', v)} />
        </PrefRow>
        <PrefRow label="Wrap long code lines">
          <PrefSwitch label="Wrap long code lines" checked={!!draft.ui_code_wrap} onChange={on => update('ui_code_wrap', on)} />
        </PrefRow>
        <PrefRow label="Response statistics" hint="Tokens and speed under each answer.">
          <PrefSwitch label="Response statistics" checked={draft.ui_message_details === 'detailed'} onChange={on => update('ui_message_details', on ? 'detailed' : 'minimal')} />
        </PrefRow>
        <PrefRow label="Reasoning summary" hint="“Thought for N s” above answers from a reasoning model.">
          <PrefSegment label="Reasoning summary" value={draft.ui_reasoning_summary || 'collapsed'} options={[['collapsed', 'Collapsed'], ['expanded', 'Expanded'], ['hidden', 'Hidden']]} onChange={v => update('ui_reasoning_summary', v)} />
        </PrefRow>
        <PrefRow label="Developer details" hint="Technical measurements in Details.">
          <PrefSwitch label="Developer details" checked={!!developer} onChange={on => local('developer', on, setDeveloper)} />
        </PrefRow>
      </fieldset>
      <div className="pref-footer">
        <span role="status">{dirty || pending ? 'Saving…' : status}</span>
        <button type="button" className="secondary-button" disabled={pending || !saved} onClick={() => apply(true)}>Reset to defaults</button>
      </div>
      {error && <p role="alert" className="settings-feedback is-error">{error}</p>}
    </section>
  );
}

// Desktop (2026-11-29): the summon shortcut, starting at sign-in, and the long-reply notification.
export const NOTIFY_KEY = 'offline-gpt-notify';
export const readNotifyDone = () => { try { return localStorage.getItem(NOTIFY_KEY) === 'true'; } catch { return false; } };
export function DesktopPreferences({ bridge }) {
  const [prefs, setPrefs] = useState(null);
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  const [notify, setNotify] = useState(readNotifyDone);
  const alive = useRef(true);
  useEffect(() => {
    alive.current = true;
    preferenceRequest(bridge, 'getDesktopPreferences').then(p => alive.current && setPrefs(p)).catch(e => alive.current && setError(e.message));
    return () => { alive.current = false; };
  }, [bridge]);
  const save = async values => {
    setPending(true); setError('');
    try { const p = await preferenceRequest(bridge, 'saveDesktopPreferences', JSON.stringify(values)); if (alive.current) setPrefs(p); }
    catch (e) { if (alive.current) setError(e.message); }
    finally { if (alive.current) setPending(false); }
  };
  const toggleNotify = on => { try { localStorage.setItem(NOTIFY_KEY, on ? 'true' : 'false'); } catch {} setNotify(on); };
  const [checking, setChecking] = useState(false);
  const [update, setUpdate] = useState(null);
  useEffect(() => {
    const done = e => { if (!alive.current) return; setChecking(false); setUpdate(e.detail?.result || null); };
    window.addEventListener('studio:update-check', done);
    return () => window.removeEventListener('studio:update-check', done);
  }, []);
  const checkNow = async () => {
    setChecking(true); setUpdate(null);
    try { const r = JSON.parse(await bridge.checkForUpdates()); if (!r.ok) throw new Error(r.error || 'The update check could not start.'); }
    catch (e) { if (alive.current) { setChecking(false); setError(e.message); } }
  };
  const shown = update || prefs?.update_last;
  const updateHint = checking ? 'Checking…'
    : prefs?.internet_never ? 'Internet access is set to Never in Internet & privacy, so update checks are off.'
    : !shown ? 'Ask GitHub whether a newer version is out. Nothing about this PC or your chats is sent.'
    : !shown.ok ? (shown.error || 'Could not reach GitHub.')
    : shown.newer ? `Offline Studio ${shown.latest} is available.`
    : `You have the latest version${shown.checked ? `, checked ${new Date(shown.checked * 1000).toLocaleDateString()}` : ''}.`;
  const shortcutHint = prefs && prefs.summon_shortcut && !prefs.summon_active && prefs.summon_error
    ? prefs.summon_error
    : `Press ${prefs?.summon_label || 'Ctrl+Alt+Space'} anywhere to bring Offline Studio forward, ready to type.`;
  return (
    <section className="appearance-workbench" aria-label="Desktop">
      <fieldset disabled={!prefs || pending} className="pref-list">
        <h3 className="pref-group">Shortcut</h3>
        <PrefRow label="Summon from anywhere" hint={shortcutHint}>
          <PrefSwitch label="Summon from anywhere" checked={!!prefs?.summon_shortcut} onChange={on => save({ summon_shortcut: on })} />
        </PrefRow>
        <h3 className="pref-group">Tray</h3>
        <PrefRow label="Icon in the taskbar tray" hint="Right-click it for New chat, Voice conversation or Quit.">
          <PrefSwitch label="Icon in the taskbar tray" checked={prefs?.tray_icon !== false} onChange={on => save({ tray_icon: on })} />
        </PrefRow>
        <h3 className="pref-group">Startup</h3>
        <PrefRow label="Start when I sign in" hint={prefs && !prefs.start_at_login_available ? 'Available in the installed app.' : 'Opens minimized when you sign in to Windows, so your first answer comes sooner.'}>
          <PrefSwitch label="Start when I sign in" checked={!!prefs?.start_at_login} onChange={on => prefs?.start_at_login_available && save({ start_at_login: on })} />
        </PrefRow>
        <h3 className="pref-group">Notifications</h3>
        <PrefRow label="Notify when a long reply finishes" hint="A Windows notification when an answer or task took 30 seconds or more.">
          <PrefSwitch label="Notify when a long reply finishes" checked={notify} onChange={toggleNotify} />
        </PrefRow>
        <h3 className="pref-group">Updates</h3>
        <PrefRow label={`Version ${prefs?.app_version || ''}`.trim()} hint={updateHint}>
          {shown?.ok && shown.newer && shown.url
            ? <a className="primary-button" href={shown.url} target="_blank" rel="noreferrer">Download {shown.latest}</a>
            : <button type="button" className="secondary-button" disabled={checking || prefs?.internet_never || !bridge?.checkForUpdates} onClick={checkNow}>{checking ? 'Checking…' : 'Check now'}</button>}
        </PrefRow>
        <PrefRow label="Check automatically" hint="Once a day at most, while Offline Studio is open. Off by default: the app stays fully offline unless you turn this on.">
          <PrefSwitch label="Check automatically" checked={!!prefs?.update_check} onChange={on => save({ update_check: on })} />
        </PrefRow>
        <h3 className="pref-group">Phone</h3>
        <PrefRow label="Use from my phone on this Wi-Fi" hint={prefs?.phone_error && !prefs?.phone_access ? prefs.phone_error : 'Chat with the model on this PC from a phone on the same home network. Nothing goes through the internet. Off by default.'}>
          <PrefSwitch label="Use from my phone on this Wi-Fi" checked={!!prefs?.phone_access} onChange={on => save({ phone_access: on })} />
        </PrefRow>
        {prefs?.phone_access && prefs.phone_url && <PrefRow label={`Open ${prefs.phone_url} on your phone`} hint={`Pairing code ${prefs.phone_code}. A new code signs out every paired phone. If Windows asks, allow Offline Studio on private networks.`}>
          <button type="button" className="secondary-button" onClick={() => save({ phone_new_code: true })}>New code</button>
        </PrefRow>}
        {prefs?.phone_access && <PrefRow label="Keep phone chats on this PC" hint="Each chat from your phone appears in the sidebar as “Phone: …”, so you can carry on here. Turn off to keep them only on the phone.">
          <PrefSwitch label="Keep phone chats on this PC" checked={prefs?.phone_save_chats !== false} onChange={on => save({ phone_save_chats: on })} />
        </PrefRow>}
      </fieldset>
      {error && <p role="alert" className="settings-feedback is-error">{error}</p>}
    </section>
  );
}

// Settings ▸ Diagnostics: this run's report (UserData/diagnostics). On by default; the button copies the summary so it
// can be pasted to an assistant. Counts refresh every 3 s while the section is open.
function diagnosticsRequest(bridge, method, ...args) {
  return new Promise((resolve, reject) => {
    if (!bridge?.[method]) return reject(new Error('Diagnostics need the desktop app.'));
    const timer = setTimeout(() => reject(new Error('Diagnostics did not answer.')), 8000);
    try {
      bridge[method](...args, raw => {
        clearTimeout(timer);
        try { const r = JSON.parse(raw); r?.ok === false ? reject(new Error(r.error || 'That didn’t work.')) : resolve(r); }
        catch { reject(new Error('Diagnostics answered in an unexpected way.')); }
      });
    } catch (e) { clearTimeout(timer); reject(e); }
  });
}
const plural = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;
export function DiagnosticsPreferences({ bridge }) {
  const [diag, setDiag] = useState(null);
  const [error, setError] = useState('');
  const [pending, setPending] = useState(false);
  const [copied, setCopied] = useState('');
  const alive = useRef(true);
  const refresh = useCallback(() => diagnosticsRequest(bridge, 'getDiagnostics').then(r => alive.current && setDiag(r.diagnostics)).catch(e => alive.current && setError(e.message)), [bridge]);
  useEffect(() => {
    alive.current = true; refresh();
    const timer = setInterval(refresh, 3000);
    return () => { alive.current = false; clearInterval(timer); };
  }, [refresh]);
  const toggle = async on => {
    setPending(true); setError('');
    try { const r = await diagnosticsRequest(bridge, 'setDiagnosticsEnabled', on); if (alive.current) setDiag(r.diagnostics); }
    catch (e) { if (alive.current) setError(e.message); }
    finally { if (alive.current) setPending(false); }
  };
  const exportReport = async () => {
    setPending(true); setError(''); setCopied('');
    try { const r = await diagnosticsRequest(bridge, 'exportDiagnostics'); if (alive.current) setCopied(r.path || ''); showToast('Diagnostics copied — paste them to your assistant'); }
    catch (e) { if (alive.current) setError(e.message); }
    finally { if (alive.current) setPending(false); }
  };
  const openFolder = () => diagnosticsRequest(bridge, 'openDiagnosticsFolder').catch(e => alive.current && setError(e.message));
  const on = !!diag?.enabled;
  const minutes = Math.floor((diag?.duration_s || 0) / 60);
  const slow = (diag?.slow_ops || 0) + (diag?.ui_blocks || 0);
  const freezes = (diag?.ui_freezes || 0) + (diag?.frontend_long_tasks || 0);
  return (
    <section className="appearance-workbench" aria-label="Diagnostics">
      <fieldset disabled={!diag || pending} className="pref-list">
        <h3 className="pref-group">This run</h3>
        <PrefRow label="Record run diagnostics" hint="Slow steps, freezes, memory spikes and errors are written to a report on this computer. Never message text, prompts or chat titles.">
          <PrefSwitch label="Record run diagnostics" checked={on} onChange={toggle} />
        </PrefRow>
        {on && <PrefRow label="Status" hint={`Recording for ${minutes ? plural(minutes, 'minute') : 'under a minute'}${diag?.screen ? ` · now on ${diag.screen}` : ''}${diag?.tasks?.length ? ` · running: ${diag.tasks.join(', ')}` : ''}`}>
          <span className="diag-counts" aria-live="polite">
            {plural(diag?.errors || 0, 'error')} · {plural(diag?.warnings || 0, 'warning')} · {plural(slow, 'slow step')} · {plural(freezes, 'freeze')} · {plural(diag?.resource_spikes || 0, 'spike')}
          </span>
        </PrefRow>}
        {on && <PrefRow label="Memory" hint={`App peak ${diag?.peak_ram_mb || 0} MB, model helpers peak ${diag?.peak_helpers_mb || 0} MB${diag?.gpu ? ` · GPU ${diag.gpu.used_mb}/${diag.gpu.total_mb} MiB` : ''}`} />}
        <h3 className="pref-group">Report</h3>
        <PrefRow label="Copy diagnostics for Claude" hint={copied ? `Copied. Also saved at ${copied}` : 'Writes the report now and copies it with its folder, ready to paste into a conversation.'}>
          <button type="button" className="primary-button diag-export" disabled={!on} onClick={exportReport}><Clipboard size={15} aria-hidden="true" /> Copy</button>
        </PrefRow>
        <PrefRow label="Open diagnostics folder" hint="The last 10 runs are kept. latest_run always holds the newest report.">
          <button type="button" className="secondary-button diag-open" onClick={openFolder}><FolderOpen size={15} aria-hidden="true" /> Open</button>
        </PrefRow>
      </fieldset>
      {error && <p role="alert" className="settings-feedback is-error">{error}</p>}
    </section>
  );
}

// E1: the home greeting. The time-of-day line first, then rotating variants on later new chats; the name is
// what the user typed in Settings ▸ Appearance (never guessed from the Windows account).
export function homeGreeting(name = "", date = new Date(), turn = 0) {
  const who = String(name || "").trim();
  const base = timeGreeting(date);
  const night = base === "Hello, night owl";
  const variants = [
    night ? (who ? `Up late, ${who}?` : "Hello, night owl.") : `${base}${who ? `, ${who}` : ""}.`,
    who ? `What’s on your mind, ${who}?` : "What’s on your mind?",
    who ? `Where should we start, ${who}?` : "Where should we start?",
  ];
  return variants[Math.abs(Number(turn) || 0) % variants.length];
}

// Home greeting by local time of day.
export function timeGreeting(date = new Date()) {
  const hour = date.getHours();
  return hour >= 5 && hour < 12 ? "Good morning" : hour >= 12 && hour < 17 ? "Good afternoon" : hour >= 17 && hour < 22 ? "Good evening" : "Hello, night owl";
}

// Every shortcut listed here is handled in main.jsx (onShortcut) or the composer; keep the two in step.
export const KEYBOARD_SHORTCUTS = [
  ['New chat', 'Ctrl N'],
  ['Search commands and chats', 'Ctrl K'],
  ['Filter chats', 'Ctrl F'],
  ['Show or hide the sidebar', 'Ctrl B'],
  ['Settings', 'Ctrl ,'],
  ['Export conversation', 'Ctrl E'],
  ['Dictate', 'Ctrl Shift D'],
  ['Copy the last response', 'Ctrl Shift C'],
  ['Temporary chat', 'Ctrl Shift N'],
  ['Thinking effort', 'Ctrl Shift M'],
  ['Go to the message box', 'Shift Esc'],
  ['Show or hide the side panel', 'Ctrl Shift B'],
  ['Model menu', 'Ctrl Shift L'],
  ['New project', 'Ctrl Shift P'],
  ['Images', 'Ctrl Shift I'],
  ['Previous / next chat', 'Ctrl Shift [ / ]'],
  ['Back / forward', 'Alt ← / →'],
  ['Switch theme (Black / Paper)', 'Ctrl Shift T'],
  ['Zoom in / out / actual size', 'Ctrl = / - / 0'],
  ['Full screen', 'F11'],
  ['Menu bar (File, Edit, View, Help)', 'Alt'],
  ['Stop the answer being written', 'Esc'],
  ['Edit your last message (empty message box)', '↑'],
  ['Close this chat', 'Ctrl W'],
  ['Quit', 'Ctrl Q'],
  ['Keyboard shortcuts', 'Ctrl /'],
  ['Send message', 'Enter'],
  ['New line', 'Shift Enter'],
  ['Close a menu or dialog', 'Esc'],
];

// Sections for the shortcuts sheet; every KEYBOARD_SHORTCUTS row belongs to exactly one.
export const SHORTCUT_GROUPS = [
  ['Chats', ['New chat', 'Temporary chat', 'Previous / next chat', 'Close this chat', 'Export conversation', 'Filter chats']],
  ['Writing', ['Send message', 'New line', 'Go to the message box', 'Edit your last message (empty message box)', 'Dictate', 'Copy the last response', 'Stop the answer being written', 'Thinking effort', 'Model menu']],
  ['Navigation', ['Search commands and chats', 'Settings', 'Images', 'New project', 'Back / forward', 'Show or hide the sidebar', 'Show or hide the side panel', 'Keyboard shortcuts']],
  ['Window', ['Switch theme (Black / Paper)', 'Zoom in / out / actual size', 'Full screen', 'Menu bar (File, Edit, View, Help)', 'Close a menu or dialog', 'Quit']],
];

export function ShortcutsDialog({ open, onClose }) {
  const sheet = useRef(null);
  const keysFor = new Map(KEYBOARD_SHORTCUTS);
  return <Dialog.Root open={open} onOpenChange={onDismiss(() => onClose())}>
    <Dialog.Portal>
      <Dialog.Backdrop className="dialog-overlay" />
      <Dialog.Popup className="command-dialog shortcuts-dialog" initialFocus={sheet}>
        <header><Dialog.Title>Keyboard shortcuts</Dialog.Title><Dialog.Close className="icon-button" aria-label="Close keyboard shortcuts"><X size={17} /></Dialog.Close></header>
        <Dialog.Description className="sr-only">Keys that work anywhere in Offline Studio.</Dialog.Description>
        <div className="shortcut-sections" ref={sheet} tabIndex={-1}>{SHORTCUT_GROUPS.map(([group, labels]) => <section key={group} aria-label={group}><h3 className="shortcut-group">{group}</h3>
          <dl className="shortcut-list">{labels.filter(label => keysFor.has(label)).map(label => <div key={label}><dt>{label}</dt><dd>{keysFor.get(label).split(' ').map((key, index) => <kbd key={index}>{key}</kbd>)}</dd></div>)}</dl></section>)}</div>
      </Dialog.Popup>
    </Dialog.Portal>
  </Dialog.Root>;
}

// Leading icon for a palette row; chats share one icon, anything unknown gets a neutral arrow.
const COMMAND_ICONS = {
  'New conversation': SquarePen, 'Search conversations': Search, 'Projects': FolderOpen, 'Knowledge & research': BookOpen,
  'Documents': FileText, 'Library': Library, 'Images': ImageIcon, 'Image studio': Sparkles, 'Models': Cpu,
  'Appearance': Palette, 'Settings': SettingsIcon, 'Agent desk': Bot, 'Workspace context': Layers,
  'Local tools & permissions': Wrench, 'Bookmarked responses': Bookmark, 'Keyboard shortcuts': Keyboard, 'Welcome tour': ShieldCheck, 'About Offline Studio': Info,
};
const isChatCommand = a => String(a.id || '').startsWith('chat-');
export function commandIcon(a) { return isChatCommand(a) ? MessageSquare : (COMMAND_ICONS[a.label] || CornerDownLeft); }

// Ctrl+K "In your messages": shows the words where they were said, so a chat can be found by what was in it.
export function highlightMatch(text, query) {
  const value = String(text || ''), needle = String(query || '').trim();
  const at = needle ? value.toLowerCase().indexOf(needle.toLowerCase()) : -1;
  if (at < 0) return value;
  return <>{value.slice(0, at)}<mark>{value.slice(at, at + needle.length)}</mark>{value.slice(at + needle.length)}</>;
}

export function CommandPalette({ open, onOpenChange, actions, searchMessages = null, onOpenMessage = null }) {
  const [query, setQuery] = useState('');
  const [messageHits, setMessageHits] = useState([]);
  useEffect(() => {
    const words = query.trim();
    if (!open || !searchMessages || words.length < 2) { setMessageHits([]); return undefined; }
    let alive = true;
    const timer = setTimeout(async () => {
      try { const hits = await searchMessages(words); if (alive) setMessageHits(Array.isArray(hits) ? hits.slice(0, 12) : []); }
      catch { if (alive) setMessageHits([]); }
    }, 180);
    return () => { alive = false; clearTimeout(timer); };
  }, [open, query, searchMessages]);
  const [index, setIndex] = useState(0);
  const input = useRef(null);
  const list = useRef(null);
  useEffect(()=>{list.current?.querySelector('[data-highlighted="true"]')?.scrollIntoView({block:'nearest'});},[index,query]);
  const results = [...actions.filter(a => commandMatches(a,query)),
    ...messageHits.map(hit => ({ id: `msg-${hit.chatId}-${hit.messageId}`, label: hit.title || 'New chat', snippet: hit.snippet, role: hit.role, messageHit: true,
      run: () => onOpenMessage?.(hit) }))];
  const sectionOf = a => a.messageHit ? 'In your messages' : (isChatCommand(a) ? 'Chats' : 'Go to');
  useEffect(()=>setIndex(i=>Math.max(0,Math.min(i,results.length-1))),[results.length]);
  // Reset before paint/focus so the first real keystroke cannot be erased.
  useLayoutEffect(() => { if (open) { setQuery(''); setIndex(0); } }, [open]);
  useEffect(() => setIndex(0), [query]);
  const choose = a => { if (!a) return; onOpenChange(false); a.run(); };
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Backdrop className="dialog-overlay"/>
        <Dialog.Popup className="command-dialog" initialFocus={input} onKeyDown={e => {
          if (e.key === 'ArrowDown' || e.key === 'ArrowUp') { e.preventDefault(); setIndex(i => Math.max(0, Math.min(results.length - 1, i + (e.key === 'ArrowDown' ? 1 : -1)))); }
          else if (e.key === 'Home' || e.key === 'End') { e.preventDefault(); setIndex(e.key === 'Home' ? 0 : Math.max(0,results.length-1)); }
          else if (e.key === 'Enter' && e.target === input.current && !e.nativeEvent.isComposing) { e.preventDefault(); choose(results[index]); }
        }}>
          <Dialog.Title className="sr-only">Go to a workspace</Dialog.Title>
          <div className="command-search"><Search size={18}/><input ref={input} aria-label="Search commands" placeholder={searchMessages ? "Search chats, messages and places" : "Where would you like to go?"} value={query} onChange={e => setQuery(e.target.value)} /><Dialog.Close aria-label="Close commands" className="icon-button"><X size={16}/></Dialog.Close></div>
          <div className="command-results" ref={list}>{results.map((a, i) => { const Icon = a.messageHit ? Search : commandIcon(a); const chat = isChatCommand(a); const heading = i === 0 || sectionOf(results[i - 1]) !== sectionOf(a) ? sectionOf(a) : ''; return <React.Fragment key={commandActionKey(a)}>{heading && <div className="command-section" aria-hidden="true">{heading}</div>}<button data-highlighted={i === index} className={(i === index ? 'command-selected' : '') + (a.messageHit ? ' command-message-hit' : '')} onFocus={() => setIndex(i)} onClick={() => choose(a)}>{a.messageHit
            ? <span className="command-label"><Icon size={15} aria-hidden="true" /><span className="command-hit-text"><span className="command-hit-title truncate">{a.label}<small>{a.role === 'user' ? 'You' : 'Answer'}</small></span><span className="command-hit-snippet">{highlightMatch(a.snippet, query)}</span></span></span>
            : <span className="command-label"><Icon size={15} aria-hidden="true" /><span className="truncate">{chat ? a.label.replace(/^Open chat: /, '') : a.label}</span></span>}{a.hint ? <small>{a.hint}</small> : null}</button></React.Fragment>; })}{!results.length && <p className="command-empty">Nothing matches “{query}”.</p>}</div>
          <footer><span>↑ ↓ Navigate · Enter Open</span><kbd>Esc</kbd></footer>
        </Dialog.Popup>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export function ContextInspector({ open, onClose, agentMode, agentPanel, autonomy, attachments, messages, bridge, modelHealth, onModels, onImages, onVoice, onLiveControl, liveSession, activeView }) {
  const [tab, setTab] = useState(agentMode ? 'agent' : 'sources');
  useEffect(() => { if (agentMode) setTab('agent'); else if (tab === 'agent') setTab('sources'); }, [agentMode]);
  const sources = useMemo(() => {
    const seen = new Set(), found = [];
    for (let i = messages.length - 1; i >= 0 && found.length < 30; i--) {
      for (const source of usedMemorySources(messages[i])) {
        const key = source.chatId + ':' + source.messageId;
        if (!seen.has(key)) { seen.add(key); found.push(source); if (found.length === 30) break; }
      }
    }
    return found.reverse();
  }, [messages]);
  const currentFiles = useMemo(()=>{
    if (attachments.length) return attachments;
    const turn=[...messages].reverse().find(m=>m.role==='user'&&(m.attachments?.length||m.attachment));
    return (turn?.attachments||(turn?.attachment?[turn.attachment]:[])).map(f=>typeof f==='string'?{path:f,name:f.split(/[\\/]/).pop()}:f);
  },[attachments,messages]);
  const traceMessage=[...messages].reverse().find(m=>m.metrics?.agent_traces?.length);
  return (
    <aside hidden={!open} className="context-inspector" aria-label="Workspace context"><PanelResizeHandle/>
      <div className="inspector-heading"><div><h2>{agentMode ? 'Agent desk' : 'Context'}</h2></div><button className="icon-button" aria-label="Close context" onClick={onClose}><PanelRightClose size={18}/></button></div>
      <div className="inspector-tabs" role="group" aria-label="Context views">{[...(agentMode ? [['agent', ShieldCheck, 'Agent']] : []), ['sources', FileText, 'Sources'], ['model', Cpu, 'Model'], ['voice', Mic, 'Voice']].map(([id, Icon, label]) => (<button key={id} aria-pressed={tab === id} onClick={() => setTab(id)}><Icon size={14}/>{label}</button>))}</div>
      <div className="inspector-body">
        <div hidden={tab !== 'agent'}>{agentMode && agentPanel}{agentMode&&traceMessage&&<AgentExecutionTraceView traces={traceMessage.metrics.agent_traces}/>}</div>
        {tab === 'sources' && <><div className="context-section-title"><FileText size={16}/><h3>{attachments.length?'Draft attachments':'Conversation attachments'}</h3><span>{currentFiles.length}</span></div>{!currentFiles.length && <div className="context-empty"><FileText size={28}/><p>Evidence starts here.</p><small>Add a file in the composer.</small></div>}{currentFiles.map((f, i) => (<article className="context-file" key={f.id || f.path || i}><FileText size={18}/><div><strong>{f.name || 'Attachment'}</strong><small>{f.kind || 'Local file'}</small></div></article>))}<h3>Conversation evidence</h3>{sources.length ? sources.map((s, i) => (<button className="context-source" key={i} onClick={() => bridge?.navigateMemorySource?.(s.chatId, s.messageId)}><strong>{s.title}</strong><small>{s.date} · {s.evidenceKind}</small></button>)) : <p className="workspace-note">No conversation evidence attached.</p>}</>}
        {tab === 'model' && <><div className="context-section-title"><Cpu size={16}/><h3>Local inference</h3></div><article className="context-model"><Cpu size={24}/><strong>{modelHealth.modelName || 'See model selector'}</strong><span className="status-pill">{(modelHealth.runtimeLoaded ?? modelHealth.loaded) ? 'Loaded' : 'Not loaded'}</span></article><dl className="context-properties"><dt>Selection</dt><dd>{modelHealth.modelSelectionState || 'See Model Manager'}</dd><dt>Backend</dt><dd>{modelHealth.backend || 'Configured local runtime'}</dd></dl><button className="primary-button" onClick={onModels}>Manage models <ChevronRight size={14}/></button>{activeView === 'studio' && <button className="secondary-button" onClick={onImages}><SlidersHorizontal size={14}/> Image configuration</button>}</>}
        {tab === 'voice' && <div className="context-voice"><div className={'context-orb ' + (liveSession.active ? 'active' : '')}><Mic size={26}/></div><h3>Live voice</h3><p role="status">{liveSession.active ? liveSession.state : 'Ready when you are.'}</p>{liveSession.active ? <><button className="primary-button" onClick={() => onLiveControl(liveSession.muted ? 'unmute' : 'mute')}>{liveSession.muted ? 'Resume listening' : 'Mute microphone'}</button><button className="secondary-button" onClick={() => onLiveControl('interrupt')}>Interrupt response</button><button className="secondary-button" onClick={() => onLiveControl('exit')}>End voice session</button></> : <button className="primary-button" onClick={onVoice}>Start live voice</button>}</div>}
      </div>
      <footer className="inspector-footer"><ShieldCheck size={13}/><span>{permissionFooter(autonomy)}</span></footer>
    </aside>
  );
}

const studioFileUrl = path => /^(file:|data:image\/)/.test(path) ? path : 'file:///' + path.replace(/\\/g, '/').split('/').map((part,i)=>i===0?part:encodeURIComponent(part)).join('/');

// Header telemetry (replaces the bottom status strip): live status while working, context use of the
// latest turn, measured speed and free memory, and Eject. Values appear only when the backend measured them.
// Pages other than chat show only the busy state and Unload: context, speed and memory describe a conversation.
export function HeaderTelemetry({modelHealth={},busy,status,elapsedSeconds,messages=[],voiceMode,onResources,onUnload,compact=false}) {
  const [ejecting,setEjecting]=useState(false),[note,setNote]=useState('');
  const ram=measuredGiB(modelHealth.freeRamBytes),gpu=measuredGiB(modelHealth.freeGpuBytes);
  const loaded=modelHealth.runtimeLoaded ?? modelHealth.loaded;
  const latest=[...messages].reverse().find(m=>m.role==='assistant'&&m.metrics);
  const speed=Number(latest?.metrics?.tokens_per_second);
  const used=Number(latest?.metrics?.prompt_tokens||0)+Number(latest?.metrics?.generated_tokens||0);
  const ctx=Number(modelHealth.effectiveContext||modelHealth.context||0);
  const share=ctx>0&&used>0?Math.min(1,used/ctx):null;
  useEffect(()=>{if(!note)return;const id=setTimeout(()=>setNote(''),4000);return()=>clearTimeout(id)},[note]);
  const eject=async()=>{setEjecting(true);try{await onUnload?.();setNote('Models unloaded')}catch(e){setNote(String(e?.message||e))}finally{setEjecting(false)}};
  return <div className="header-telemetry" role="group" aria-label="Local runtime">
    {busy&&<span className="telemetry-pill is-busy" role="status" title={status}><span className="telemetry-spinner" aria-hidden="true"/><span className="telemetry-text">{status||'Working…'}</span>{Number.isFinite(elapsedSeconds)&&elapsedSeconds>0?<span className="telemetry-elapsed">{elapsedSeconds}s</span>:null}</span>}
    {!busy&&note&&<span className="telemetry-pill" role="status">{note}</span>}
    {!compact&&share!==null&&<span className={'telemetry-pill context-meter'+(share>.85?' is-high':'')} title={`Context used by the latest turn: ${used.toLocaleString()} of ${ctx.toLocaleString()} tokens`} aria-label={`Context ${Math.round(share*100)} percent used`}><span className="context-ring" style={{'--share':share}} aria-hidden="true"/>{Math.round(share*100)}%</span>}
    {!compact&&Number.isFinite(speed)&&speed>0&&<span className="telemetry-pill" title="Generation speed of the latest answer">{speed.toFixed(1)} tok/s</span>}
    {!compact&&(ram||gpu)&&<button type="button" className="telemetry-pill telemetry-optional" onClick={onResources} title={'Free memory (latest reading)'+(ram?` · system RAM ${ram}`:'')+(gpu?` · GPU ${gpu}`:'')+' · open Runtime status'} aria-label={'Free memory'+(ram?`: RAM ${ram}`:'')+(gpu?`, VRAM ${gpu}`:'')}>{ram&&<span>RAM {ram.replace(' GiB','G')}</span>}{ram&&gpu&&<span className="telemetry-sep" aria-hidden="true"/>}{gpu&&<span>VRAM {gpu.replace(' GiB','G')}</span>}</button>}
    {loaded&&<button type="button" className="telemetry-eject" onClick={eject} disabled={ejecting||busy||voiceMode} title={busy?'Stop the answer before unloading':voiceMode?'End Live Voice before unloading':'Unload models and free memory'} aria-label="Unload models"><PowerOff size={15}/></button>}
  </div>;
}

export function RuntimeStatusBar({modelHealth={},busy,status,elapsedSeconds,messages=[],onModels,onResources}) {
  const ram=measuredGiB(modelHealth.freeRamBytes),gpu=measuredGiB(modelHealth.freeGpuBytes);
  const loaded=modelHealth.runtimeLoaded ?? modelHealth.loaded;
  // Show speed only if the backend supplied it, never generate a display estimate.
  const latest=[...messages].reverse().find(m=>m.role==='assistant');
  const speed=latest?.metrics?.tokens_per_second;
  return <footer className="runtime-statusbar" aria-label="Local runtime status"><button onClick={onModels} title="Open models"><span className="status-dot"/>{formatModelName(modelHealth.runtimeModelName||modelHealth.modelName).name}{loaded?' · loaded':''}</button><span className="status-summary" title={busy?status:'Ready'}>{busy?status:'Ready'}{busy&&Number.isFinite(elapsedSeconds)?` · ${elapsedSeconds}s`:''}</span>{Number.isFinite(speed)&&speed>0&&<span>{speed.toFixed(1)} tok/s</span>}{ram&&<button onClick={onResources} title="Available system RAM; latest backend reading">RAM {ram} free</button>}{gpu&&<button className="gpu-status" onClick={onResources} title="Available GPU memory; latest backend reading">VRAM {gpu} free</button>}<span className="status-private"><ShieldCheck size={12}/>On this computer</span></footer>;
}

const ASPECT_PRESETS = [
  { label: '16:9 Landscape', value: '1024x576', ratio: '16:9' },
  { label: '1:1 Square', value: '768x768', ratio: '1:1' },
  { label: '9:16 Portrait', value: '576x1024', ratio: '9:16' },
  { label: '21:9 Ultrawide', value: '1280x544', ratio: '21:9' },
  { label: '4K UHD', value: '3840x2160', ratio: 'UHD' },
];

/** Paints a large original (often 3840x2160) at stage size. The image is decoded and
 *  downscaled on the CPU (createImageBitmap) so QtWebEngine never needs a 4K GPU
 *  texture; with the chat model resident, VRAM is tight and such textures fail silently. */
export function StagePreview({ src, alt, ready, onReady, onError }) {
  const canvas = useRef(null);
  useEffect(() => {
    let cancelled = false;
    const img = new Image();
    img.decoding = 'async';
    img.onload = async () => {
      try {
        const host = canvas.current?.parentElement?.getBoundingClientRect();
        const dpr = window.devicePixelRatio || 1;
        const fit = Math.min(1, ((host?.width || 1280) * dpr) / img.naturalWidth, ((host?.height || 720) * dpr) / img.naturalHeight);
        const w = Math.max(1, Math.round(img.naturalWidth * fit)), h = Math.max(1, Math.round(img.naturalHeight * fit));
        const bitmap = await createImageBitmap(img, { resizeWidth: w, resizeHeight: h, resizeQuality: 'high' });
        if (cancelled || !canvas.current) { bitmap.close?.(); return; }
        canvas.current.width = w; canvas.current.height = h;
        canvas.current.getContext('2d').drawImage(bitmap, 0, 0);
        bitmap.close?.(); onReady?.();
      } catch { if (!cancelled) onError?.(); }
    };
    img.onerror = () => { if (!cancelled) onError?.(); };
    img.src = src;
    return () => { cancelled = true; img.onload = img.onerror = null; img.src = ''; };
  }, [src]);
  return <canvas ref={canvas} role="img" aria-label={alt} className={'studio-stage-canvas ' + (ready ? 'is-ready' : 'is-loading')}/>;
}

export function ImageStudio({ onPrompt, onSettings, onLibrary, images=[], busy=false, status='', onPreview, detail=null }) {
  const [text, setText] = useUIState('studioPrompt','');
  const [format, setFormat] = useUIState('studioCanvas','1024x576');
  const [selected, setSelected] = useUIState('studioSelected','');
  const [failed, setFailed] = useState('');
  const recent = useMemo(() => recentStudioImages(images), [images]);
  const image = recent.find(i => (i.path || i.image_path) === selected) || recent[0];
  const path = image?.path || image?.image_path;
  // Library thumbnails load instantly; full-resolution originals (often 4K PNG,
  // 20+ MB) are decoded only for the selected preview, after its thumbnail shows.
  const thumbOf = i => (!i?.thumbnailUnavailable && (i?.thumbnail || i?.thumbnail_path)) || i?.path || i?.image_path;
  const [fullReady, setFullReady] = useState('');
  const [seedLocked, setSeedLocked] = useUIState('studioSeedLock', false);
  const [seed, setSeed] = useUIState('studioSeed', '');
  const [negative, setNegative] = useUIState('studioNegative', '');
  const [compare, setCompare] = useState(false);
  const progress = studioProgress(busy ? status : '');
  // Before/after: an edit, enhancement or upscale is compared with the image it came from.
  const parent = image?.parentId ? images.find(i => i.id === image.parentId && (i.path || i.image_path) && i.fileExists !== false) : null;
  const parentPath = parent?.path || parent?.image_path;
  useEffect(() => { if (!parentPath) setCompare(false); }, [parentPath]);
  const randomSeed = () => String((crypto.getRandomValues(new Uint32Array(1))[0] % 2147483646) + 1);
  const toggleLock = () => { if (!seedLocked && !/^\d+$/.test(String(seed))) setSeed(image?.seed ? String(image.seed) : randomSeed()); setSeedLocked(!seedLocked); };
  return (
    <section className="workspace-view creation-workspace">
      <div className="studio-controls">
        <h1>Image studio</h1>
        <form
          className="studio-brief"
          onSubmit={e => {
            e.preventDefault();
            if (!busy && text.trim()) onPrompt(text.trim(), null, {
              seed: seedLocked && /^\d+$/.test(String(seed)) ? Number(seed) : null,
              negative: negative.trim(),
              brief: { aspect: (ASPECT_PRESETS.find(p => p.value === format) || {}).ratio, aspect_changed: false, tier: detail?.level, tier_changed: false },
            });
          }}
        >
          <label htmlFor="studio-description">Your prompt</label>
          <textarea
            id="studio-description"
            aria-label="Studio image description"
            placeholder="Describe the image you have in mind…"
            value={text}
            onChange={e => setText(e.target.value)}
          />

          <div className="studio-aspect-section">
            <span className="studio-aspect-label">Aspect ratio presets</span>
            <div className="studio-aspect-chips" role="group" aria-label="Aspect ratio selector">
              {ASPECT_PRESETS.map(preset => (
                <button
                  key={preset.value}
                  type="button"
                  className={`studio-chip ${format === preset.value ? 'is-active' : ''}`}
                  aria-pressed={format === preset.value}
                  onClick={() => setFormat(preset.value)}
                  title={`${preset.label} (${preset.value})`}
                >
                  <span className="studio-chip-ratio">{preset.ratio}</span>
                  <span className="studio-chip-dim">{preset.value}</span>
                </button>
              ))}
            </div>
          </div>

          {detail?.ready && <div className="studio-aspect-section">
            <span className="studio-aspect-label">Detail</span>
            <div className="studio-aspect-chips" role="radiogroup" aria-label="Image detail level">
              {DETAIL_LEVELS.map(([id, name, tip]) => (
                <button key={id} type="button" role="radio" aria-checked={detail.level === id} className={`studio-chip ${detail.level === id ? 'is-active' : ''}`} title={tip} onClick={() => detail.change(id)} disabled={busy}>
                  <span className="studio-chip-ratio">{name}</span>
                  <span className="studio-chip-dim">{tip.split(' · ')[0]}</span>
                </button>
              ))}
            </div>
            {detail.level !== 'standard' && ['1280x544', '3840x2160'].includes(format) === false && <small className="workspace-note">Size comes from the Detail level; the preset sets the shape.</small>}
          </div>}

          <div className="studio-seed-row">
            <span className="studio-aspect-label" id="studio-seed-label">Seed</span>
            <button type="button" className={'studio-seed-lock' + (seedLocked ? ' is-on' : '')} aria-pressed={seedLocked} onClick={toggleLock}
              title={seedLocked ? 'Seed locked: the same seed repeats a composition' : 'Random seed each time; click to lock one'}>
              {seedLocked ? <Lock size={14}/> : <LockOpen size={14}/>}<span>{seedLocked ? 'Locked' : 'Random'}</span>
            </button>
            <input className="studio-seed-input" aria-labelledby="studio-seed-label" inputMode="numeric" disabled={!seedLocked}
              value={seedLocked ? seed : ''} placeholder={seedLocked ? "Seed number" : "New each time"} onChange={e => setSeed(e.target.value.replace(/\D/g, '').slice(0, 10))}/>
            <button type="button" className="studio-seed-action" disabled={!seedLocked} onClick={() => setSeed(randomSeed())} title="New random seed" aria-label="New random seed"><Dices size={15}/></button>
            {image?.seed !== undefined && image?.seed !== '' && image?.seed !== null && (
              <button type="button" className="studio-seed-action studio-seed-reuse" onClick={() => { setSeed(String(image.seed)); setSeedLocked(true); }} title="Lock the seed of the image shown on the right">Use this image's seed · {image.seed}</button>
            )}
          </div>
          <details className="studio-negative" open={negative ? true : undefined}>
            <summary>Negative prompt{negative.trim() ? <span className="studio-negative-count">on</span> : null}</summary>
            <textarea aria-label="Negative prompt" placeholder="What to keep out, e.g. blurry, text, watermark, extra fingers" value={negative} maxLength={600} onChange={e => setNegative(e.target.value)}/>
            <small className="workspace-note">Used when Guidance (CFG) is above 1 in Generation settings; FLUX at CFG 1 ignores negative prompts.</small>
          </details>
          <div className="studio-submit">
            <button type="submit" className="primary-button studio-generate" disabled={busy || !text.trim()}>
              <Sparkles size={15}/> Generate
            </button>
          </div>
          <small className="workspace-note">Runs on this PC with your local FLUX model. The prompt opens in chat so you can follow progress.</small>
        </form>
        <details className="studio-options">
          <summary>Generation & editing</summary>
          <div className="workspace-toolbar">
            <button type="button" className="secondary-button" onClick={onSettings}>
              <SlidersHorizontal size={15}/> Generation settings
            </button>
            <button type="button" className="secondary-button" onClick={onLibrary}>
              Edit in Library
            </button>
          </div>
        </details>
      </div>

      <div className="studio-preview">
        <div className="studio-stage">
          {busy && /image|flux|generat|diffusion|step|decod|upscal/i.test(status) ? (
            <div className="studio-empty studio-generating" role="status">
              {progress ? <>
                <strong className="studio-step">Step {progress.step}/{progress.total}</strong>
                <div className="studio-progress" role="progressbar" aria-label={progress.label} aria-valuemin={0} aria-valuemax={progress.total} aria-valuenow={progress.step}><span style={{ width: `${Math.round(progress.step / progress.total * 100)}%` }}/></div>
                <p>{progress.label}</p>
              </> : <><span className="studio-spinner" aria-hidden="true"/><p>{status}</p></>}
            </div>
          ) : compare && parentPath && path && failed !== path ? (
            <BeforeAfter before={studioFileUrl(parentPath)} after={studioFileUrl(path)} label={image.operation || 'edit'}/>
          ) : path && failed !== path ? (
            <>
              {fullReady !== path && <img className="studio-stage-thumb" src={studioFileUrl(thumbOf(image))} alt="" aria-hidden="true"/>}
              <StagePreview
                key={path}
                src={studioFileUrl(path)}
                alt={image.displayName || image.prompt || 'Saved local image'}
                ready={fullReady === path}
                onReady={() => setFullReady(path)}
                onError={() => setFailed(path)}
              />
            </>
          ) : (
            <div className="studio-empty">
              <ImageIcon size={28}/>
              <p>
                {path
                  ? 'This preview is unavailable. Open Library to inspect the saved file.'
                  : 'Generated images appear here. Describe an image and press Generate.'}
              </p>
            </div>
          )}
        </div>
        <div className="studio-preview-caption">
          <span>{busy ? status : image?.displayName || image?.prompt || 'Local image workspace'}</span>
          {parentPath && path && !busy && (
            <button type="button" className="secondary-button" aria-pressed={compare} onClick={() => setCompare(v => !v)} title="Compare with the image this one was made from">
              {compare ? 'Hide compare' : 'Before / after'}
            </button>
          )}
          {path && (
            <button
              type="button"
              className="secondary-button"
              onClick={() => onPreview?.(path, image.dimensions)}
            >
              Open preview
            </button>
          )}
        </div>
        <div className="studio-recent" aria-label="Recent saved images">
          {recent.map((i, idx) => {
            const p = i.path || i.image_path;
            return (
              <button
                key={`${p}-${i.id || idx}`}
                type="button"
                title={i.displayName || i.prompt || 'Saved image'}
                aria-label={i.displayName || i.prompt || 'Saved image'}
                aria-pressed={p === path}
                onClick={() => {
                  setSelected(p);
                  setFailed('');
                }}
              >
                <img src={studioFileUrl(thumbOf(i))} alt="" loading="lazy" decoding="async"/>
              </button>
            );
          })}
        </div>
      </div>
    </section>
  );
}

/** "Generating image · step 7 of 28" (from the image engine) → {step, total, label}. */
export function studioProgress(status) {
  const m = String(status || '').match(/^(.*?)\s*·?\s*step\s+(\d+)\s+of\s+(\d+)/i);
  if (!m) return null;
  const step = Number(m[2]), total = Number(m[3]);
  if (!total || step > total) return null;
  return { step, total, label: (m[1] || 'Generating image').replace(/\s*·\s*$/, '').trim() || 'Generating image' };
}
/** Before/after slider: the newer image is revealed from the left up to the handle. Keyboard: arrows / Home / End. */
export function BeforeAfter({ before, after, label = 'edit' }) {
  const [pos, setPos] = useState(50);
  const box = useRef(null);
  const fromPointer = e => { const r = box.current?.getBoundingClientRect(); if (r?.width) setPos(Math.max(0, Math.min(100, ((e.clientX - r.left) / r.width) * 100))); };
  return (
    <div ref={box} className="before-after" onPointerDown={e => { e.currentTarget.setPointerCapture?.(e.pointerId); fromPointer(e); }} onPointerMove={e => { if (e.buttons) fromPointer(e); }}>
      <StagePreview src={before} alt="Before" ready onReady={() => {}} onError={() => {}}/>
      <div className="before-after-top" style={{ clipPath: `inset(0 ${100 - pos}% 0 0)` }}>
        <StagePreview src={after} alt={`After ${label}`} ready onReady={() => {}} onError={() => {}}/>
      </div>
      <span className="before-after-tag is-before">Before</span><span className="before-after-tag is-after">After</span>
      <input type="range" className="before-after-range" min="0" max="100" step="1" value={Math.round(pos)} aria-label="Before and after comparison"
        aria-valuetext={`${Math.round(pos)}% after`} onChange={e => setPos(Number(e.target.value))}/>
      <span className="before-after-handle" style={{ left: `${pos}%` }} aria-hidden="true"/>
    </div>
  );
}
// Small app-wide toast: showToast('Saved') from anywhere; one host renders it.
// action: optional { label, run } (PARITY D3 undo); a toast with an action stays 5 s.
export function showToast(text, action = null) { window.dispatchEvent(new CustomEvent('studio:toast', { detail: { text: plainError(text, 'That didn’t work. Please try again.'), action } })); }
export const TOAST_LIMIT = 3;
/** Newest last; at most `limit` shown. A repeat of the newest plain text refreshes it instead of stacking. */
export function pushToast(list, toast, limit = TOAST_LIMIT) {
  const last = list[list.length - 1];
  const base = last && !last.action && !toast.action && last.text === toast.text ? list.slice(0, -1) : list;
  return [...base, toast].slice(-limit);
}
// Toasts stack (up to three), each with its own timer, so a second toast never drops the first one's Undo.
export function ToastHost() {
  const [toasts, setToasts] = useState([]);
  useEffect(() => {
    const timers = new Map();
    let counter = 0;
    const remove = id => { clearTimeout(timers.get(id)); timers.delete(id); setToasts(list => list.filter(t => t.id !== id)); };
    const onToast = e => {
      const action = e.detail?.action, text = e.detail?.text;
      if (!text) return;
      const id = `${Date.now()}-${counter++}`;
      setToasts(list => pushToast(list, { text, action, id }));
      timers.set(id, setTimeout(() => remove(id), action ? 5000 : 2400));
    };
    window.addEventListener('studio:toast', onToast);
    return () => { timers.forEach(clearTimeout); window.removeEventListener('studio:toast', onToast); };
  }, []);
  const dismiss = id => setToasts(list => list.filter(t => t.id !== id));
  return <div className="toast-host" role="status" aria-live="polite">{toasts.map(toast => <div className="studio-toast" key={toast.id}><Check size={14} aria-hidden="true" />{toast.text}{toast.action && <button type="button" className="studio-toast-action" onClick={() => { const run = toast.action.run; dismiss(toast.id); run?.(); }}>{toast.action.label}</button>}</div>)}</div>;
}
