import {ReactNode, useEffect, useRef, useState} from 'react'
import {Activity, Bell, ChevronDown, ChevronLeft, ChevronRight, Command, LogOut, Maximize2, Minimize2, Menu, Moon, RadioTower, Search, Settings, ShieldCheck, Sun, User, X} from 'lucide-react'
import {preference, remember, Theme} from './preferences'
import './workspace.css'
import './dashboard.css'

type Navigation = [string, string, ReactNode][]
type SearchItem = {key:string; title:string; detail:string; open:()=>void}
const groups = [
  ['Overview', ['dashboard','operations']],
  ['Network Operations', ['incidents','downDetector','towerHealth','alerts','sites','devices','links','sectors','topology']],
  ['Wireless and RF', ['rf','rfops','analytics','troubleshooting']],
  ['Infrastructure and GIS', ['map','unified','planning','fiberIntegration','ipam','equipment','field','maintenanceOps']],
  ['Customers', ['customerHealth','customers','applications','customerStatus']],
  ['Business Intelligence', ['networkFinance','networkAnalytics']],
  ['FCC Compliance', ['fccBdc']],
  ['Communications', ['notifications']],
  ['Administration', ['settings']],
] as const

export default function Workspace({children, nav, page, title, role, username, go, signOut, resources, notifications, refresh, sync, busy, error, lastLoaded, showHeading=true, contentAs="main", showLogout=true, notificationsLoaded=true}: {
  children:ReactNode; showHeading?:boolean; contentAs?:"main"|"div"; showLogout?:boolean; notificationsLoaded?:boolean; nav:Navigation; page:string; title:string; role:string|null; username:string;
  go:(id:any)=>void; signOut:()=>void; resources:SearchItem[];
  notifications:{key:string;title:string;detail:string}[]; refresh:()=>void; sync:()=>void; busy:boolean; error:string; lastLoaded:string|null;
}) {
  const [theme,setTheme]=useState<Theme>(()=>preference<string>('theme','dark')==='light'?'light':'dark')
  const [compact,setCompact]=useState(()=>preference<boolean>('compact',false)===true)
  const [closed,setClosed]=useState<string[]>(()=>{const v=preference<unknown>('groups',[]);return Array.isArray(v)?v.filter(x=>typeof x==='string'):[]})
  const [small,setSmall]=useState(()=>matchMedia('(max-width:900px)').matches),[nocMode,setNocMode]=useState(false),[fullscreenNote,setFullscreenNote]=useState('')
  const [mobile,setMobile]=useState(false), [query,setQuery]=useState(''), [search,setSearch]=useState(false)
  const [tray,setTray]=useState<'notifications'|'profile'|null>(null)
  const searchRef=useRef<HTMLInputElement>(null), menuRef=useRef<HTMLButtonElement>(null), opener=useRef<HTMLElement|null>(null)
  const mobilePanel=useRef<HTMLElement>(null), searchPanel=useRef<HTMLDivElement>(null)
  useEffect(()=>{remember('theme',theme)},[theme])
  useEffect(()=>{remember('compact',compact)},[compact])
  useEffect(()=>{remember('groups',closed)},[closed])
  useEffect(()=>{const media=matchMedia('(max-width:900px)');const change=()=>setSmall(media.matches);media.addEventListener('change',change);return()=>media.removeEventListener('change',change)},[])
  useEffect(()=>{const change=()=>{if(!document.fullscreenElement)setNocMode(false)};document.addEventListener('fullscreenchange',change);return()=>document.removeEventListener('fullscreenchange',change)},[])
  async function toggleNoc(){setFullscreenNote('');if(nocMode){setNocMode(false);if(document.fullscreenElement)await document.exitFullscreen();return}setNocMode(true);try{await document.documentElement.requestFullscreen()}catch{setFullscreenNote('NOC display mode active; browser fullscreen is unavailable. Use the exit button to restore navigation.')}}
  function dismiss(){setSearch(false);setTray(null);setMobile(false);opener.current?.focus()}
  useEffect(()=>{
    function key(e:KeyboardEvent){
      if((e.ctrlKey||e.metaKey)&&e.key.toLowerCase()==='k'){e.preventDefault();opener.current=document.activeElement as HTMLElement;setSearch(true);setTray(null)}
      if(e.key==='Escape'){dismiss();if(!document.fullscreenElement)setNocMode(false)}
      if(e.key==='Tab'&&(mobile||search)){
        const panel=search?searchPanel.current:mobilePanel.current
        const nodes=Array.from(panel?.querySelectorAll<HTMLElement>('button:not([disabled]),input,a[href]')||[]).filter(x=>x.getClientRects().length)
        if(!nodes.length)return
        const first=nodes[0],last=nodes[nodes.length-1]
        if(e.shiftKey&&document.activeElement===first){e.preventDefault();last.focus()}
        else if(!e.shiftKey&&document.activeElement===last){e.preventDefault();first.focus()}
      }
    }
    document.addEventListener('keydown',key);return()=>document.removeEventListener('keydown',key)
  },[mobile,search])
  useEffect(()=>{if(search)searchRef.current?.focus();else if(mobile)mobilePanel.current?.querySelector<HTMLButtonElement>('button')?.focus()},[search,mobile])
  const hits=query.trim()?resources.filter(r=>(r.title+' '+r.detail).toLowerCase().includes(query.trim().toLowerCase())).slice(0,12):resources.slice(0,6)
  const group=groups.find(([,ids])=>(ids as readonly string[]).includes(page))?.[0]||'Workspace'
  function openSearch(){opener.current=document.activeElement as HTMLElement;setSearch(true);setTray(null)}
  const Content=contentAs
  return <div data-page={page} className={`noc-workspace ${compact?'noc-compact':''} ${nocMode?'noc-display-mode':''}`} data-ui-theme={theme}>
    <a className="noc-skip" href="#noc-main">Skip to main content</a>
    {mobile&&<div className="noc-scrim" onClick={()=>{setMobile(false);menuRef.current?.focus()}}/>}
    <aside ref={mobilePanel} className={`noc-sidebar ${mobile?'is-open':''}`} aria-label="Application navigation" aria-hidden={small&&!mobile} {...(small&&!mobile?{inert:''} as any:{})} {...(mobile?{role:'dialog','aria-modal':true}: {})}>
      <div className="noc-brand"><span className="noc-brand-mark"><RadioTower size={21}/></span><div><strong>Northwest Ohio</strong><span>Broadband · AI NOC</span></div><button className="noc-mobile-close noc-icon" aria-label="Close navigation" onClick={()=>{setMobile(false);menuRef.current?.focus()}}><X size={18}/></button></div>
      <button className="noc-workspace-switch" onClick={()=>go('dashboard')} title="Open network overview"><span className="noc-avatar">NW</span><span><b>Network operations</b><small>Private workspace</small></span><ChevronDown size={15}/></button>
      <nav aria-label="Main navigation">{groups.map(([name,ids])=>{
        const items=ids.flatMap(id=>nav.filter(([key])=>key===id));if(!items.length)return null
        const isClosed=closed.includes(name)
        return <section className="noc-nav-group" key={name}><button className="noc-group-toggle" aria-expanded={!isClosed} aria-controls={'noc-group-'+name.replaceAll(' ','-')} onClick={()=>setClosed(isClosed?closed.filter(x=>x!==name):[...closed,name])}><span>{name}</span><ChevronDown size={13}/></button><div id={'noc-group-'+name.replaceAll(' ','-')} hidden={isClosed}>{items.map(([id,label,icon])=><button key={id} aria-label={label} title={label} aria-current={page===id?'page':undefined} className={page===id?'is-active':''} onClick={()=>{go(id);setMobile(false)}}>{icon}<span>{label}</span>{page===id&&<span className="noc-nav-active"/>}</button>)}</div></section>
      })}</nav>
      {showLogout&&<button className="noc-sidebar-logout" onClick={signOut}><LogOut size={15}/><span>Log out</span></button>}<div className="noc-sidebar-foot"><ShieldCheck size={16}/><span>Read-only monitoring</span><button className="noc-icon noc-collapse" aria-label={compact?'Expand sidebar':'Collapse sidebar'} onClick={()=>setCompact(!compact)}>{compact?<ChevronRight size={16}/>:<ChevronLeft size={16}/>}</button></div>
    </aside>
    <div className="noc-body">
      <header className="noc-topbar"><div className="noc-breadcrumb"><button ref={menuRef} className="noc-icon menu" aria-label="Open navigation" aria-expanded={mobile} onClick={()=>{opener.current=menuRef.current;setMobile(true)}}><Menu size={20}/></button><span>{group}</span><ChevronRight size={13}/><strong>{title}</strong></div>
        <div className="noc-top-tools">{(page==='dashboard'||nocMode)&&<button className="noc-icon" aria-label={nocMode?'Exit full-screen NOC mode':'Enter full-screen NOC mode'} aria-pressed={nocMode} onClick={()=>{void toggleNoc()}}>{nocMode?<Minimize2 size={17}/>:<Maximize2 size={17}/>}</button>}<button className="noc-search-trigger" aria-label="Search authorized resources" onClick={openSearch}><Search size={16}/><span>Search workspace</span><kbd>⌘ K</kbd></button><button className="noc-icon" aria-label={theme==='dark'?'Switch to light theme':'Switch to dark theme'} onClick={()=>setTheme(theme==='dark'?'light':'dark')}>{theme==='dark'?<Sun size={18}/>:<Moon size={18}/>}</button><button className="noc-icon noc-notification-trigger" aria-label="Notification center" aria-expanded={tray==='notifications'} onClick={()=>setTray(tray==='notifications'?null:'notifications')}><Bell size={18}/>{notifications.length>0&&<i/>}</button><button className="noc-profile-trigger" aria-label="User profile" aria-expanded={tray==='profile'} onClick={()=>setTray(tray==='profile'?null:'profile')}><User size={16}/><span>{username||role||'Account'}</span><ChevronDown size={12}/></button></div>
      </header>
      {tray&&<section className="noc-popover" aria-label={tray==='profile'?'User profile menu':'Notification summary'}><div className="noc-panel-heading"><h2>{tray==='profile'?'Your workspace':'Notifications'}</h2><button className="noc-icon" aria-label="Close panel" onClick={()=>setTray(null)}><X size={16}/></button></div>{tray==='profile'?<><p>Signed in as <b>{username||'authorized user'}</b><br/><span className="noc-muted">{role} · existing NOC permissions</span></p>{role==='admin'&&<button className="noc-button" onClick={()=>go('settings')}><Settings size={15}/>System settings</button>}</>:<><p className="noc-muted">{notificationsLoaded?'Loaded alert and monitoring evidence. Viewing does not acknowledge or approve a notification.':'Alert evidence is not loaded in this module. Open notification management to review authorized evidence.'}</p>{notifications.slice(0,6).map(n=><article className="noc-notice" key={n.key}><b>{n.title}</b><small>{n.detail}</small></article>)}{notificationsLoaded&&!notifications.length&&<p>No alerts in the loaded response.</p>}{nav.some(([id])=>id==='notifications')&&<button className="noc-button" onClick={()=>{go('notifications');setTray(null)}}>Open notification management<ChevronRight size={14}/></button>}</>}</section>}
      <Content id="noc-main" className="noc-main content" tabIndex={-1}>{showHeading&&<div className="noc-page-heading"><div><div className="noc-overline">NETWORK OPERATIONS</div><h1>{title}</h1><p>{page==='dashboard'?'A clear view of network conditions, evidence and operational priorities.':'Northwest Ohio Broadband · authorized operational workspace'}</p></div><div className="noc-page-actions">{role==='admin'&&<button className="noc-button noc-sync-action" onClick={sync} disabled={busy}>Sync UISP</button>}<span className="noc-updated">{lastLoaded?'Updated '+new Date(lastLoaded).toLocaleTimeString([],{hour:'2-digit',minute:'2-digit'}):'Awaiting data'}</span><button className="noc-button" onClick={refresh} disabled={busy}><Activity size={15}/>{busy?'Refreshing…':'Refresh data'}</button></div></div>}{fullscreenNote&&<p className="noc-fullscreen-note" role="status">{fullscreenNote}</p>}{error&&<div className="noc-message" role="alert">{error}</div>}{children}<footer className="noc-footer"><span>Northwest Ohio Broadband · AI NOC</span><span>Private access · Human-reviewed actions</span></footer></Content>
    </div>
    {search&&<div className="noc-search-overlay" onMouseDown={e=>{if(e.target===e.currentTarget)dismiss()}}><div ref={searchPanel} role="dialog" aria-modal="true" aria-labelledby="noc-search-title" className="noc-command"><h2 id="noc-search-title">Search workspace</h2><div className="noc-command-input"><Search size={20}/><input ref={searchRef} aria-label="Search devices, towers and navigation" placeholder="Search devices, towers, incidents…" value={query} onChange={e=>setQuery(e.target.value)}/><button className="noc-icon" aria-label="Close search" onClick={dismiss}><X size={18}/></button></div><p className="noc-muted">Authorized loaded records only; not a complete customer or document search.</p><div className="noc-search-results">{hits.map(r=><button key={r.key} onClick={()=>{r.open();setSearch(false);setQuery('')}}><span><b>{r.title}</b><small>{r.detail}</small></span><ChevronRight size={16}/></button>)}{!hits.length&&<p>No matching loaded resources.</p>}</div><small className="noc-muted"><Command size={12}/> Ctrl/⌘ K to search · Esc to close</small></div></div>}
  </div>
}
