import { Route, Routes } from "react-router-dom";

import { Footer, Header } from "./components/Chrome.jsx";
import Home from "./pages/Home.jsx";
import Issue from "./pages/Issue.jsx";
import MapPage from "./pages/MapPage.jsx";
import Pulse from "./pages/Pulse.jsx";
import Report from "./pages/Report.jsx";

export default function App() {
  return (
    <div className="flex min-h-screen flex-col">
      <Header />
      <main className="flex-1">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/report" element={<Report />} />
          <Route path="/issue/:id" element={<Issue />} />
          <Route path="/map" element={<MapPage />} />
          <Route path="/pulse" element={<Pulse />} />
          <Route path="*" element={<NotFound />} />
        </Routes>
      </main>
      <Footer />
    </div>
  );
}

function NotFound() {
  return (
    <div className="mx-auto max-w-2xl px-4 py-24 text-center">
      <p className="eyebrow">Not found</p>
      <h1 className="mt-3 font-display text-3xl font-extrabold">
        There is nothing at this address
      </h1>
      <p className="mt-2 text-slate">The issue may have been removed, or the link is wrong.</p>
      <a href="/" className="btn-primary mt-8">
        Back to reporting
      </a>
    </div>
  );
}
