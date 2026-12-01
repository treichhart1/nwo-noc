import {ReactNode,useEffect,useState} from 'react'
import Workspace from './Workspace'
import {Page,nav,routes,visibleNavigation} from './navigation'
import {logout,request} from '../lib/api'

/** Shared presentation only. Each module retains its own server authorization and workflows. */
export default function ModuleFrame({page,children}:{page:Page;children:ReactNode}){
 const[me,setMe]=useState<{role:string;username:string}|null>(null),[error,setError]=useState('')
 useEffect(()=>{let active=true;request('/auth/me').then(r=>{if(active)setMe(r)}).catch(()=>{if(active)setError('Unable to verify your workspace session. Reload to retry.')});return()=>{active=false}},[])
 if(!me)return <div className="loading" role={error?'alert':'status'}>{error||'Verifying workspace permissions…'}</div>
 const items=visibleNavigation(me.role)
 function go(id:Page){const query=routes[id];location.assign(query?'/?'+query+'=home':'/?workspace='+id)}
 const title=nav.find(n=>n[0]===page)?.[1]||'Workspace'
 return <Workspace page={page} title={title} nav={items} role={me.role} username={me.username} go={go} showHeading={false} contentAs={page==='maintenanceOps'?'main':'div'} showLogout={page!=='field'} resources={items.map(([id,title])=>({key:id,title,detail:'Authorized workspace navigation',open:()=>go(id)}))} notifications={[]} notificationsLoaded={false} refresh={()=>{}} sync={()=>{}} busy={false} error={error} lastLoaded={null} signOut={async()=>{try{await logout();location.assign('/')}catch{setError('Logout could not revoke the session. Retry when the service recovers.')}}}><div className="noc-module-page" data-module={page}>{items.some(([id])=>id===page)?children:<section role="alert"><h1>Access restricted</h1><p>Your role does not authorize this workspace.</p></section>}</div></Workspace>
}
