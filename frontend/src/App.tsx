import { Navigate, NavLink, Outlet, Route, Routes, useNavigate } from 'react-router-dom'
import { saveSession, session } from './api'
import Candidate from './pages/Candidate'
import Dashboard from './pages/Dashboard'
import Login from './pages/Login'
import NewInterview from './pages/NewInterview'
import ProblemForm from './pages/ProblemForm'
import Problems from './pages/Problems'
import Review from './pages/Review'
import Room from './pages/Room'
import System from './pages/System'

function StaffLayout() {
  const s = session()
  const nav = useNavigate()
  if (!s) return <Navigate to="/login" replace />
  return (
    <div className="shell">
      <header className="top">
        <NavLink to="/" className="brand"><img src="/favicon.svg" alt="" width={26} /> <span>Tech<b>Interview</b></span></NavLink>
        <nav>
          <NavLink to="/" end>Interviews</NavLink>
          <NavLink to="/new">New interview</NavLink>
          <NavLink to="/problems">Problems</NavLink>
          <NavLink to="/system">System</NavLink>
        </nav>
        <div className="who">{s.user.name} <span className="role">{s.user.role}</span>
          <button className="link" onClick={() => { saveSession(null); nav('/login') }}>Sign out</button></div>
      </header>
      <main><Outlet /></main>
    </div>
  )
}

function RequireStaff({ children }: { children: React.ReactNode }) {
  return session() ? <>{children}</> : <Navigate to="/login" replace />    // checked on every visit, not once
}

export default function App() {
  return (
    <Routes>
      <Route path="/login" element={<Login />} />
      <Route path="/join/:token" element={<Candidate />} />
      <Route path="/interviews/:id" element={<RequireStaff><Room /></RequireStaff>} />
      <Route element={<StaffLayout />}>
        <Route path="/" element={<Dashboard />} />
        <Route path="/new" element={<NewInterview />} />
        <Route path="/problems" element={<Problems />} />
        <Route path="/problems/new" element={<ProblemForm />} />
        <Route path="/problems/:id/edit" element={<ProblemForm />} />
        <Route path="/system" element={<System />} />
        <Route path="/interviews/:id/review" element={<Review />} />
      </Route>
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  )
}
