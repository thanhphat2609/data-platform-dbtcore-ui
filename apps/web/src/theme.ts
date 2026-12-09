// Light, dark or the system's choice. The choice is kept in localStorage; the resolved theme is set on <html
// data-theme> before the first paint (main.tsx), and tokens.css switches colors on it.
export type ThemeChoice = "system" | "light" | "dark";

const KEY = "strata.theme";
const dark = () => window.matchMedia("(prefers-color-scheme: dark)");

export function themeChoice(): ThemeChoice {
  const v = localStorage.getItem(KEY);
  return v === "light" || v === "dark" ? v : "system";
}

function apply(choice: ThemeChoice) {
  const resolved = choice === "system" ? (dark().matches ? "dark" : "light") : choice;
  document.documentElement.dataset.theme = resolved;
}

export function setTheme(choice: ThemeChoice) {
  if (choice === "system") localStorage.removeItem(KEY);
  else localStorage.setItem(KEY, choice);
  apply(choice);
}

/** Apply the stored choice now, and follow the system while the choice is "system". */
export function initTheme() {
  apply(themeChoice());
  dark().addEventListener("change", () => apply(themeChoice()));
}
