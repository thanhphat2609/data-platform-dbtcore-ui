// Following logs streamed as Server-Sent Events: a run's, or a Studio terminal command's.
import { ApiError, headers, type RunStatus } from "./api";

/** Follow a log streamed as Server-Sent Events (over fetch, so the same headers as other calls are sent):
 * one `data:` per line, then `event: end` with the final status, which is returned. */
export async function followEvents(
  url: string,
  onLine: (line: string) => void,
  signal: AbortSignal,
): Promise<string | null> {
  const res = await fetch(url, { headers: headers(), signal });
  if (!res.ok || !res.body) throw new ApiError(res.status, "Could not open the log stream");
  const reader = res.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  let final: string | null = null;
  for (;;) {
    const { value, done } = await reader.read();
    if (done) break;
    buffer += value;
    let sep: number;
    while ((sep = buffer.indexOf("\n\n")) !== -1) {
      const event = buffer.slice(0, sep);
      buffer = buffer.slice(sep + 2);
      const isEnd = event.startsWith("event: end");
      const data = event
        .split("\n")
        .find((l) => l.startsWith("data: "))
        ?.slice(6);
      if (data === undefined) continue;
      if (isEnd) final = (JSON.parse(data) as { status: string }).status;
      else onLine(JSON.parse(data) as string);
    }
  }
  return final;
}

/** Follow a run's log. */
export async function followLogs(
  runId: string,
  onLine: (line: string) => void,
  signal: AbortSignal,
): Promise<RunStatus | null> {
  return (await followEvents(`/api/v1/runs/${runId}/logs`, onLine, signal)) as RunStatus | null;
}
