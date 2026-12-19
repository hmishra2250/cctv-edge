export const dynamic = "force-dynamic";

import { siteWifi } from "@/lib/site-wifi";
import { Dashboard } from "@/components/dashboard";
import { discoverCameras } from "@/lib/discovery";
import { provisionLiveStreams } from "@/lib/live-streams";
import { configuredTimeZone } from "@/lib/server-time-zone";
import { zonedDate, zonedSecondOfDay } from "@/lib/time-zone";

export default async function DashboardPage() {
  const now = Date.now();
  const timeZone = configuredTimeZone();
  const today = zonedDate(now, timeZone);
  const initialSeconds = zonedSecondOfDay(now, timeZone);
  const discovered = await discoverCameras();
  const cameras = await provisionLiveStreams(discovered).catch((error) => {
    console.error("Live stream provisioning failed", error instanceof Error ? error.message : error);
    return discovered;
  });
  return <Dashboard initialWifi={await siteWifi()} cameras={cameras} today={today} initialSeconds={initialSeconds} timeZone={timeZone} />;
}
