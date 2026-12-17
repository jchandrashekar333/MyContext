import { useEffect, useState } from "react";
import { api, getStoredToken, setStoredToken } from "./api";
import { LoginPage } from "./components/LoginPage";
import { Workspace } from "./components/Workspace";
import type { User } from "./types";

export function App() {
  const [user, setUser] = useState<User | null>(null);
  const [checking, setChecking] = useState(true);

  useEffect(() => {
    const token = getStoredToken();
    if (!token) {
      setChecking(false);
      return;
    }
    api
      .me()
      .then((res) => setUser(res.user))
      .catch(() => {
        setStoredToken(null);
      })
      .finally(() => setChecking(false));
  }, []);

  if (checking) {
    return (
      <div className="h-screen w-screen bg-[#0B0B0B] text-white flex items-center justify-center text-xs font-mono-code">
        Loading MyContext...
      </div>
    );
  }

  if (!user) {
    return <LoginPage onSuccess={setUser} />;
  }

  return (
    <Workspace
      user={user}
      onLogout={() => {
        setStoredToken(null);
        setUser(null);
      }}
    />
  );
}

export default App;
