import { Link, useNavigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";
import "./Navbar.css";

export default function Navbar() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();

  const handleLogout = () => {
    logout();
    navigate("/login");
  };

  if (!user) return null;

  return (
    <nav className="ct-navbar">
      <Link to="/dashboard" className="ct-navbar-brand">
        <svg className="ct-logo" width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round"><path d="M12 2L2 7l10 5 10-5-10-5z"/><path d="M2 17l10 5 10-5"/><path d="M2 12l10 5 10-5"/></svg>
        <span className="ct-brand-name">Career Twin AI</span>
      </Link>
      <div className="ct-navbar-links">
      </div>
      <div className="ct-navbar-user">
        <span className="ct-user-name">{user.name}</span>
        <button className="ct-logout-btn" onClick={handleLogout}>Logout</button>
      </div>
    </nav>
  );
}
