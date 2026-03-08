import { createContext, useContext, useEffect, useMemo, useState } from "react";

const SessionContext = createContext(null);

const initialState = {
  userId: "demo-user",
  company: "Amazon",
  role: "SDE-1",
  githubUsername: "",
  leetcodeUsername: "",
  atcoderUsername: "",
  codeforcesUsername: "",
  codechefUsername: "",
  resumeText: "",
  scores: { DSA: 43, "System Design": 28, Behavioral: 78, "CS Fundamentals": 55 },
  gapScores: { DSA: 57, "System Design": 72, Behavioral: 22, "CS Fundamentals": 45 },
};

export function SessionProvider({ children }) {
  const [state, setState] = useState(() => {
    try {
      const saved = sessionStorage.getItem("careerpilot_react_session");
      return saved ? JSON.parse(saved) : initialState;
    } catch {
      return initialState;
    }
  });

  useEffect(() => {
    sessionStorage.setItem("careerpilot_react_session", JSON.stringify(state));
  }, [state]);

  const value = useMemo(() => ({ state, setState }), [state]);
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

export function useSession() {
  return useContext(SessionContext);
}
