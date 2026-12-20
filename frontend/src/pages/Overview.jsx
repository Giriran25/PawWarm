import AppShell from "../components/AppShell.jsx";
import Dashboard from "./Dashboard.jsx";
import ScrollDive from "../components/ScrollDive.jsx";

export default function Overview() {
  return (
    <>
      <ScrollDive />
      <div id="priority-board" className="overview-board">
        <AppShell><Dashboard /></AppShell>
      </div>
    </>
  );
}
