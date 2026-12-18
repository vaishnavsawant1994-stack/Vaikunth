export type RetryableSplitRequest={request_id:string;provider:string;model:string;retryable:boolean};

export function findRetryableSplitRequest<T extends RetryableSplitRequest>(requests:T[],requestId:string):T|null{
 return requests.find(request=>request.request_id===requestId&&request.retryable&&!!request.provider)||null;
}
