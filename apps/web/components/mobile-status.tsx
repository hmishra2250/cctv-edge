"use client";

import { useEffect, useState } from "react";

export function MobileStatus() {
  const [online, setOnline] = useState(true);
  const [showHelp, setShowHelp] = useState(false);
  useEffect(() => {
    const update = () => setOnline(navigator.onLine);
    update();
    window.addEventListener("online", update);
    window.addEventListener("offline", update);
    return () => { window.removeEventListener("online", update); window.removeEventListener("offline", update); };
  }, []);
  return <div className="mobile-status">
    {!online && <p className="connection-banner" role="alert">You are offline. Connect to the site network or Tailscale to view cameras.</p>}
    <button className="install-help-toggle" type="button" aria-expanded={showHelp} onClick={() => setShowHelp((value) => !value)}>Install on your phone</button>
    {showHelp && <div className="install-help" role="region" aria-label="Install CCTV Edge">
      <strong>Your private camera app</strong>
      <p>On iPhone, open this console in Safari, tap Share, then Add to Home Screen. On Android, open the browser menu and choose Install app or Add to Home screen.</p>
      <p>Use the secure HTTPS address on your site network or Tailscale. Sign in when asked. Live video needs a connection to your site.</p>
      <button type="button" onClick={() => setShowHelp(false)}>Got it</button>
    </div>}
  </div>;
}
