type PushState = {id:string|null; optedIn:boolean};
export type PushEvent = {previous:PushState; current:PushState};
export type SDK = {init:(x:object)=>Promise<void>; login:(id:string,token:string)=>Promise<void>; logout:()=>Promise<void>; updateUserJwt:(id:string,token:string)=>Promise<void>; User:{addEventListener:(event:string,cb:()=>void)=>void; removeEventListener:(event:string,cb:()=>void)=>void; PushSubscription:PushState & {optIn:()=>Promise<void>;optOut:()=>Promise<void>;addEventListener:(event:string,cb:(e:PushEvent)=>void)=>void;removeEventListener:(event:string,cb:(e:PushEvent)=>void)=>void}}};
declare global { interface Window { OneSignalDeferred:Array<(sdk:SDK)=>void> } }
let sdkPromise:Promise<SDK>|undefined;
export function getSDK(appId:string):Promise<SDK> {
 if(!window.isSecureContext) return Promise.reject(new Error('Browser push requires HTTPS or localhost.'));
 if(!sdkPromise) sdkPromise=new Promise<SDK>((resolve,reject)=>{
  window.OneSignalDeferred=window.OneSignalDeferred||[];
  window.OneSignalDeferred.push(async sdk=>{try {await sdk.init({appId,serviceWorkerPath:'OneSignalSDKWorker.js',allowLocalhostAsSecureOrigin:location.hostname==='localhost'});resolve(sdk);} catch(e){reject(e);}});
  const script=document.createElement('script'); script.src='https://cdn.onesignal.com/sdks/web/v16/OneSignalSDK.page.js'; script.async=true; script.onerror=()=>reject(new Error('Could not load OneSignal SDK.')); document.head.appendChild(script);
 }).catch(error=>{sdkPromise=undefined;throw error;});
 return sdkPromise;
}
