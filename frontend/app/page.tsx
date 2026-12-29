import { MissionControls, MissionList, MissionProvider } from "@/components/MissionWorkspace";
import { TopBar } from "@/components/TopBar";

export default function Home() {
  return (
    <MissionProvider>
      <TopBar />
      <main className="shell">
        <MissionControls />
        <MissionList />
      </main>
    </MissionProvider>
  );
}
