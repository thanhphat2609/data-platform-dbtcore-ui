import { Keyboard, Monitor, Moon, Palette, Sun } from "lucide-react";
import { useState } from "react";
import { setTheme, themeChoice, type ThemeChoice } from "../../theme";

const CHOICES: { value: ThemeChoice; label: string; Icon: typeof Sun }[] = [
  { value: "system", label: "System", Icon: Monitor },
  { value: "light", label: "Light", Icon: Sun },
  { value: "dark", label: "Dark", Icon: Moon },
];

/** Theme for this browser, and where the keyboard shortcuts are. */
export function Appearance() {
  const [choice, setChoice] = useState(themeChoice);
  const pick = (value: ThemeChoice) => {
    setTheme(value);
    setChoice(value);
  };
  return (
    <section className="card" aria-labelledby="appearance">
      <header className="card__header">
        <div>
          <h2 id="appearance">
            <Palette size={16} aria-hidden="true" />
            Appearance
          </h2>
          <p className="muted">
            Theme for this browser. <em>System</em> follows your computer&apos;s light or dark setting.
          </p>
        </div>
      </header>
      <div className="card__body appearance">
        <div className="segmented" role="group" aria-label="Theme">
          {CHOICES.map(({ value, label, Icon }) => (
            <button key={value} type="button" aria-pressed={choice === value} onClick={() => pick(value)}>
              <Icon size={14} aria-hidden="true" />
              {label}
            </button>
          ))}
        </div>
        <p className="muted appearance__keys">
          <Keyboard size={14} aria-hidden="true" /> Press <kbd>?</kbd> for keyboard shortcuts, <kbd>Ctrl</kbd>{" "}
          <kbd>K</kbd> (<kbd>⌘</kbd> <kbd>K</kbd> on a Mac) to search and jump anywhere.
        </p>
      </div>
    </section>
  );
}
