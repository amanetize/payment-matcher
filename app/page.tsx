"use client";

import { useEffect, useState } from "react";

export default function Home() {
  const [reply, setReply] = useState("calling the Python function...");

  useEffect(() => {
    fetch("/api/hello")
      .then((res) => res.json())
      .then((data) => setReply(JSON.stringify(data, null, 2)))
      .catch((err) => setReply("Python function failed: " + err));
  }, []);

  return (
    <main>
      <h1>Payment Matcher</h1>
      <p>Hello world check: this page asks the Python function at /api/hello for a reply.</p>
      <pre style={{ background: "#f4f4f4", padding: 12 }}>{reply}</pre>
    </main>
  );
}
