import { PageHeader } from "../components/ui";
import { Account } from "./settings/Account";
import { Appearance } from "./settings/Appearance";
import { ApiTokens } from "./settings/ApiTokens";
import { GitHubApp } from "./settings/GitHubApp";
import { Notifications } from "./settings/Notifications";

export function SettingsPage() {
  return (
    <>
      <PageHeader title="Settings" />
      <Account />
      <Appearance />
      <ApiTokens />
      <Notifications />
      <GitHubApp />
    </>
  );
}
