import { useEffect, useState } from "react";

export default function useApi(url, interval = 2000, enabled = true) {

  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {

    if (!enabled) return;

    const controller = new AbortController();

    let stopped = false;
    let timer;

    async function load() {

      try {

        const response = await fetch(url, {
          signal: controller.signal
        });

        if (!response.ok) {
          throw new Error(`HTTP ${response.status}`);
        }

        const result = await response.json();

        if (!stopped) {
          setData(result);
          setError(null);
        }

      } catch (err) {

        if (!stopped && err.name !== "AbortError") {
          setError(err.message);
        }

      } finally {

        if (!stopped) {
          setLoading(false);
          timer = setTimeout(load, interval);
        }
      }
    }

    load();

    return () => {
      stopped = true;
      clearTimeout(timer);
      controller.abort();
    };

  }, [url, interval, enabled]);

  return { data, error, loading };
}