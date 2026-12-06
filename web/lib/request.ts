/** JSON request to the local API, with readable errors for timeouts, lost connections and non-JSON replies. */
export async function jsonRequest<T>(url:string,options?:RequestInit,timeoutMs=15000):Promise<T>{
  let response:Response;
  try{response=await fetch(url,{...options,headers:{Accept:'application/json',...options?.headers},signal:options?.signal||AbortSignal.timeout(timeoutMs)});}
  catch(exc){
    if(exc instanceof DOMException&&(exc.name==='TimeoutError'||exc.name==='AbortError'))throw new Error('The local app did not respond in time. Try again in a moment.');
    throw new Error('The local app cannot be reached. Check that the service is running.');
  }
  if(!(response.headers.get('content-type')||'').includes('application/json'))throw new Error(response.ok?'The local app cannot be reached. Check that the service is running.':`The local app returned an error (${response.status}). Check that the service is running.`);
  const value=await response.json();
  if(!response.ok)throw new Error(typeof value?.error==='string'?value.error:`The request could not be completed (${response.status}).`);
  return value as T;
}
