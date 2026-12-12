export type BoundedHistory<T>={messages:T[];dropped:number};

/** Keep only the newest messages retained by the frontend history window. */
export function appendBoundedHistory<T>(existing:readonly T[],appended:readonly T[],limit:number):BoundedHistory<T>{
 const safeLimit=Number.isInteger(limit)&&limit>0?limit:1;
 const combined=[...existing,...appended];
 const dropped=Math.max(0,combined.length-safeLimit);
 return {messages:dropped?combined.slice(dropped):combined,dropped};
}
