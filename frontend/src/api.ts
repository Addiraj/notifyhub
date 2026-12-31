import axios from 'axios';

export const api = axios.create({ baseURL: import.meta.env.VITE_API_BASE_URL || 'http://127.0.0.1:8000/api', timeout: 45000 });
export type User = { id:number; name:string; email:string; phone_number:string; is_staff:boolean; last_login:string|null };
export type Session = { access:string; refresh:string; user:User };
let session:Session|null = null;
let onSession:(value:Session|null)=>void = () => {};
let refreshing:Promise<string>|null = null;
export function setSession(value:Session|null) { session=value; onSession(value); }
export function subscribeSession(fn:(value:Session|null)=>void) { onSession=fn; }
api.interceptors.request.use(config => {
 const base=new URL(api.defaults.baseURL || '/',window.location.href);
 const target=new URL(config.url || '',base);
 if(target.origin!==base.origin) throw new Error('Refusing to send credentials to a different origin.');
 if(session) config.headers.Authorization=`Bearer ${session.access}`;
 return config;
});
api.interceptors.response.use(r=>r, async error=>{
 const config=error.config;
 if(error.response?.status !== 401 || !config || config._retried || !session || /\/auth\/(login|refresh)\//.test(config.url || '')) return Promise.reject(error);
 config._retried=true;
 try {
  if (!refreshing) refreshing=axios.post(`${api.defaults.baseURL}/auth/refresh/`,{refresh:session.refresh},{timeout:15000}).then(r=>{
   if(!session) throw new Error('Session ended');
   setSession({...session,access:r.data.access,refresh:r.data.refresh || session.refresh});
   return r.data.access as string;
  }).finally(()=>{refreshing=null;});
  const token=await refreshing; config.headers.Authorization=`Bearer ${token}`;
  if (/\/auth\/logout\//.test(config.url || '') && session) config.data=JSON.stringify({refresh:session.refresh});
  return api(config);
 } catch(e) { setSession(null); return Promise.reject(e); }
});
export function errorMessage(error:unknown):string {
 if (axios.isAxiosError(error)) {
  const d=error.response?.data?.error?.details ?? error.response?.data;
  const flatten=(x:unknown):string => typeof x==='string'?x:Array.isArray(x)?x.map(flatten).join(' '):x && typeof x==='object'?Object.entries(x).map(([k,v])=>`${k}: ${flatten(v)}`).join(' '):'';
  return flatten(d) || (error.code==='ECONNABORTED'?'Request timed out. Please check the activity log before retrying.':'Unable to reach the server.');
 }
 return error instanceof Error?error.message:'Something went wrong.';
}
export async function all<T>(path:string):Promise<T[]> { let next:string|null=path; const rows:T[]=[]; while(next) { const r:import('axios').AxiosResponse<{results:T[];next:string|null}>=await api.get(next); rows.push(...r.data.results); next=r.data.next; } return rows; }
