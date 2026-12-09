import { PageHeader } from "../components/ui";
import { Account } from "./settings/Account";
import { ApiTokens } from "./settings/ApiTokens";
import { GitHubApp } from "./settings/GitHubApp";

export function SettingsPage() {
  return (
    <>
      <PageHeader title="Settings" />
      <Account />
      <ApiTokens />
      <GitHubApp />
    </>
  );
}
