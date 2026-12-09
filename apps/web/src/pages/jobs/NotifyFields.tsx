// The job editor's notifications: which outcomes to report, and to which channels.
import { Link } from "react-router-dom";
import { notifications, OUTCOMES, type Outcome } from "../../api-notifications";
import { useLoad } from "../../components/ui";

const toggle = <T,>(list: T[], value: T) => (list.includes(value) ? list.filter((x) => x !== value) : [...list, value]);

export function NotifyFields({
  on,
  channelIds,
  onChange,
}: {
  on: Outcome[];
  channelIds: string[];
  onChange: (on: Outcome[], channelIds: string[]) => void;
}) {
  const channels = useLoad(() => notifications.channels());
  return (
    <fieldset className="field form-grid__wide">
      <legend className="field__label">Notifications</legend>
      {channels.data?.length === 0 ? (
        <span className="field__hint">
          No channels yet: an admin adds Slack, webhook or email channels in <Link to="/settings">Settings</Link>.
        </span>
      ) : (
        <>
          <div className="chips" role="group" aria-label="Notify when the run">
            {OUTCOMES.map((o) => (
              <label key={o.value} className="chip">
                <input
                  type="checkbox"
                  checked={on.includes(o.value)}
                  onChange={() => onChange(toggle(on, o.value), channelIds)}
                />
                {o.label}
              </label>
            ))}
          </div>
          <div className="chips" role="group" aria-label="Notification channels">
            {channels.data?.map((c) => (
              <label key={c.id} className="chip">
                <input
                  type="checkbox"
                  checked={channelIds.includes(c.id)}
                  onChange={() => onChange(on, toggle(channelIds, c.id))}
                />
                {c.name}
              </label>
            ))}
          </div>
          <span className="field__hint">
            When a run ends as checked, the channels checked here get its job, outcome, failed tasks and a link.
          </span>
        </>
      )}
    </fieldset>
  );
}
