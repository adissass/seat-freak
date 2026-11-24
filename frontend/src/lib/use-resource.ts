import { useEffect, useRef, useState } from "react";

export function useResource<T>(
  key: string | null,
  load: (signal: AbortSignal) => Promise<T>,
) {
  const loader = useRef(load);
  loader.current = load;
  const [revision, setRevision] = useState(0);
  const [state, setState] = useState<{
    key: string | null;
    data?: T;
    error?: Error;
    loading: boolean;
  }>({ key: null, loading: true });
  useEffect(() => {
    if (key === null) {
      setState({ key, loading: false });
      return;
    }
    const controller = new AbortController();
    setState({ key, loading: true });
    Promise.resolve()
      .then(() => loader.current(controller.signal))
      .then(
        (data) => {
          if (!controller.signal.aborted)
            setState({ key, data, loading: false });
        },
        (error) => {
          if (!controller.signal.aborted)
            setState({ key, error, loading: false });
        },
      );
    return () => controller.abort();
  }, [key, revision]);
  const current = state.key === key ? state : { key, loading: key !== null };
  return { ...current, reload: () => setRevision((value) => value + 1) };
}
