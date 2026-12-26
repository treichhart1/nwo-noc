const BASE = "/api"
export const getToken=()=>localStorage.getItem("nwo_token")
export const setToken=(v:string|null)=>v?localStorage.setItem("nwo_token",v):localStorage.removeItem("nwo_token")
export function responseError(detail:unknown,status:number){
  if(typeof detail==='string'&&detail.trim())return detail.replace(/[\u0000-\u001f\u007f]/g,' ').slice(0,500)
  if(Array.isArray(detail)){
    const fields=[...new Set(detail.flatMap(item=>Array.isArray(item?.loc)?[item.loc.filter((v:unknown)=>typeof v==='string'||typeof v==='number').filter((v:string|number)=>!['body','query','path'].includes(String(v))).map((v:string|number)=>String(v).slice(0,80)).join('.')]:[]).filter(Boolean))].slice(0,5)
    return 'Request validation failed.'+(fields.length?' Review: '+fields.join(', ')+'.':' Check the required fields.')
  }
  return `Request failed (${status})`
}
export async function request(path:string, init:RequestInit={}){
  const headers=new Headers(init.headers); if(getToken()) headers.set("Authorization",`Bearer ${getToken()}`)
  const r=await fetch(BASE+path,{...init,headers}); const data=await r.json().catch(()=>({}))
  if(r.status===401){setToken(null);location.href="/"}
  if(!r.ok) throw Object.assign(new Error(responseError(data?.detail,r.status)),{status:r.status})
  return data
}
export async function login(username:string,password:string){
  const body=new URLSearchParams({username,password})
  const r=await fetch(BASE+"/auth/login",{method:"POST",headers:{"Content-Type":"application/x-www-form-urlencoded"},body})
  const data=await r.json().catch(()=>({})); if(!r.ok) throw new Error(responseError(data?.detail,r.status)); return data
}
export async function logout(){
  const token=getToken()
  if(token){const r=await fetch(BASE+'/auth/logout',{method:'POST',headers:{Authorization:`Bearer ${token}`}});if(!r.ok&&r.status!==401)throw new Error('Server logout could not revoke this session. Retry when service recovers.')}
  setToken(null)
}
