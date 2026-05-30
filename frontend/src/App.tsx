import { useEffect, useState } from "react";
import { Home } from "./components/Home";
import { Room } from "./components/Room";

function currentCode(): string | null {
  const m = window.location.pathname.match(/^\/r\/([A-Za-z0-9]+)/);
  return m ? m[1].toUpperCase() : null;
}

export function navigate(path: string): void {
  window.history.pushState({}, "", path);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

export function App() {
  const [code, setCode] = useState<string | null>(currentCode());

  useEffect(() => {
    const onPop = () => setCode(currentCode());
    window.addEventListener("popstate", onPop);
    return () => window.removeEventListener("popstate", onPop);
  }, []);

  return (
    <div className="app">
      <header className="topbar">
        <span className="brand" onClick={() => navigate("/")}>
          ♣ German Whist ♥
        </span>
      </header>
      <main>{code ? <Room code={code} /> : <Home />}</main>
    </div>
  );
}
