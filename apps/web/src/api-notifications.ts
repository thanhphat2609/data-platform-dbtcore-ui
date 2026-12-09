// Notification channels: where job runs are reported (Slack, a webhook, email).
import { request } from "./api";

export type ChannelKind = "slack" | "webhook" | "email";
export type Outcome = "failed" | "success" | "cancelled";
export const OUTCOMES: { value: Outcome; label: string }[] = [
  { value: "failed", label: "Failed" },
  { value: "success", label: "Succeeded" },
  { value: "cancelled", label: "Cancelled" },
];

export interface Channel {
  id: string;
  name: string;
  kind: ChannelKind;
  url_host: string | null; // the URL itself is a secret: only its host comes back
  recipients: string[];
  created_at: string;
  updated_at: string;
}
export interface ChannelInput {
  name: string;
  kind: ChannelKind;
  url?: string;
  recipients?: string[];
}

export const notifications = {
  channels: () => request<Channel[]>("GET", "/notification-channels"),
  create: (body: ChannelInput) => request<Channel>("POST", "/notification-channels", body),
  remove: (id: string) => request<void>("DELETE", `/notification-channels/${id}`),
  test: (id: string) => request<{ ok: boolean }>("POST", `/notification-channels/${id}/test`),
};
