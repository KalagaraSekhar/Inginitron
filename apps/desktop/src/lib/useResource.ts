import { useCallback, useEffect, useEffectEvent, useState } from "react";
import { errorMessage } from "../api/errors";

export type Resource<T> = {
  data: T | undefined;
  error: string;
  /** True while a request is in flight, including a refresh that still shows old data. */
  loading: boolean;
  reload: () => void;
};

type Settled<T> = { key: string; token: string; data?: T; error: string };

/**
 * Loads data for a key and ignores answers that arrive after the key changed.
 * A null or empty key means "nothing to load". Bumping `version` refetches in place.
 */
export function useResource<T>(requested: string | null, load: () => Promise<T>, version = 0): Resource<T> {
  const key = requested || null;
  const [nonce, setNonce] = useState(0);
  const [settled, setSettled] = useState<Settled<T> | null>(null);
  const token = key === null ? null : `${key}#${version}#${nonce}`;
  const start = useEffectEvent(load);

  useEffect(() => {
    if (key === null || token === null) return;
    let cancelled = false;
    start().then(
      (data) => { if (!cancelled) setSettled({ key, token, data, error: "" }); },
      (error: unknown) => {
        if (cancelled) return;
        setSettled((previous) => ({
          key, token, error: errorMessage(error, "Could not load this data."),
          data: previous?.key === key ? previous.data : undefined,
        }));
      },
    );
    return () => { cancelled = true; };
  }, [key, token]);

  const current = settled?.key === key ? settled : null;
  return {
    data: current?.data,
    error: current?.token === token ? current?.error ?? "" : "",
    loading: token !== null && current?.token !== token,
    reload: useCallback(() => setNonce((value) => value + 1), []),
  };
}
