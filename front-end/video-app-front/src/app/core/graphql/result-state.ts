export interface ResultState<T> {
    loading: boolean;
    error: string | null
    data: T | null;
}

/** The state of a request nobody has answered yet, holding `data` meanwhile. */
export function initialResultState<T>(data: T): ResultState<T> {
  return { loading: true, error: null, data };
}

export function withoutUndefined<T>(result: T[]): T[] {
  return result.filter(r => r != undefined);
}
