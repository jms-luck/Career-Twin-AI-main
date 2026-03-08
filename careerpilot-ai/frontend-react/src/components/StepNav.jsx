import { Link, useLocation } from "react-router-dom";

const steps = [
  ["/skill-gap", "1. Skill Gap"],
  ["/roadmap", "2. Roadmap"],
  ["/daily", "3. Daily"],
  ["/progress", "4. Progress"],
  ["/analytics", "5. Analytics"],
  ["/predictor", "6. Predictor"],
  ["/calendar", "7. Calendar"],
  ["/career-insights", "8. Career Insights"],
];

export default function StepNav() {
  const location = useLocation();
  return (
    <nav className="step-nav">
      {steps.map(([to, label]) => (
        <Link key={to} to={to} className={location.pathname === to ? "active" : ""}>
          {label}
        </Link>
      ))}
    </nav>
  );
}
