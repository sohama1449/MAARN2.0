import { Navigate, Route, Routes } from "react-router-dom";
import { homeFor, RequireRole, useAuth } from "./auth/AuthContext";
import Layout from "./components/Layout";
import { I18nProvider } from "./lib/i18n";
import { FullPageSpinner } from "./components/ui";

import Landing from "./pages/public/Landing";
import Login from "./pages/public/Login";
import RegisterFarmer from "./pages/public/RegisterFarmer";
import RegisterBuyer from "./pages/public/RegisterBuyer";
import VerifyEmail from "./pages/public/VerifyEmail";
import { ForgotPassword, ResetPassword } from "./pages/public/PasswordReset";
import Legal from "./pages/public/Legal";

import FarmerDashboard from "./pages/farmer/Dashboard";
import Farms from "./pages/farmer/Farms";
import FarmDetail from "./pages/farmer/FarmDetail";
import CropCycles from "./pages/farmer/CropCycles";
import CropCycleDetail from "./pages/farmer/CropCycleDetail";
import Calendar from "./pages/farmer/Calendar";
import Inventory from "./pages/farmer/Inventory";
import Weather from "./pages/farmer/Weather";
import CropHealth from "./pages/farmer/CropHealth";
import Analysis, { AnalysisDetail } from "./pages/farmer/Analysis";
import Assistant from "./pages/farmer/Assistant";
import Economics from "./pages/farmer/Economics";
import FarmerMandi from "./pages/farmer/Mandi";
import Knowledge from "./pages/farmer/Knowledge";

import BuyerDashboard from "./pages/buyer/Dashboard";
import Marketplace, { ListingDetail } from "./pages/buyer/Marketplace";
import BuyerVerification from "./pages/buyer/Verification";

import AdminDashboard from "./pages/admin/Dashboard";
import AdminVerifications from "./pages/admin/Verifications";
import AdminUsers from "./pages/admin/Users";
import AdminListings from "./pages/admin/Listings";
import AdminOrders from "./pages/admin/Orders";
import AdminCrops from "./pages/admin/Crops";
import AdminKnowledge from "./pages/admin/Knowledge";
import AdminSystem from "./pages/admin/System";
import AdminAudit from "./pages/admin/Audit";

import MarketPrices from "./pages/shared/MarketPrices";
import { EnquiriesList, EnquiryDetail } from "./pages/shared/Enquiries";
import { OrdersList, OrderDetail } from "./pages/shared/Orders";
import Notifications from "./pages/shared/Notifications";
import Settings from "./pages/shared/Settings";

function Shared() {
  return (
    <>
      <Route path="notifications" element={<Notifications />} />
      <Route path="settings" element={<Settings />} />
    </>
  );
}

export default function App() {
  const { user, loading } = useAuth();
  if (loading) return <FullPageSpinner />;
  return (
    <I18nProvider key={user?.id ?? "anon"} initial={user?.preferred_language ?? "en"}>
      <Routes>
        <Route path="/" element={user ? <Navigate to={homeFor(user.role)} replace /> : <Landing />} />
        <Route path="/login" element={<Login />} />
        <Route path="/register/farmer" element={<RegisterFarmer />} />
        <Route path="/register/buyer" element={<RegisterBuyer />} />
        <Route path="/verify-email" element={<VerifyEmail />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/terms" element={<Legal kind="terms" />} />
        <Route path="/privacy" element={<Legal kind="privacy" />} />

        <Route path="/farmer" element={<RequireRole role="farmer"><Layout /></RequireRole>}>
          <Route index element={<FarmerDashboard />} />
          <Route path="farms" element={<Farms />} />
          <Route path="farms/:id" element={<FarmDetail />} />
          <Route path="crops" element={<CropCycles />} />
          <Route path="crops/:id" element={<CropCycleDetail />} />
          <Route path="calendar" element={<Calendar />} />
          <Route path="inventory" element={<Inventory />} />
          <Route path="weather" element={<Weather />} />
          <Route path="crop-health" element={<CropHealth />} />
          <Route path="analysis" element={<Analysis />} />
          <Route path="analysis/:id" element={<AnalysisDetail />} />
          <Route path="assistant" element={<Assistant />} />
          <Route path="economics" element={<Economics />} />
          <Route path="market" element={<MarketPrices />} />
          <Route path="mandi" element={<FarmerMandi />} />
          <Route path="mandi/enquiries/:id" element={<EnquiryDetail />} />
          <Route path="mandi/orders/:id" element={<OrderDetail />} />
          <Route path="knowledge" element={<Knowledge />} />
          {Shared()}
        </Route>

        <Route path="/buyer" element={<RequireRole role="buyer"><Layout /></RequireRole>}>
          <Route index element={<BuyerDashboard />} />
          <Route path="marketplace" element={<Marketplace />} />
          <Route path="saved" element={<Marketplace savedOnly />} />
          <Route path="listings/:id" element={<ListingDetail />} />
          <Route path="enquiries" element={<EnquiriesList />} />
          <Route path="enquiries/:id" element={<EnquiryDetail />} />
          <Route path="orders" element={<OrdersList />} />
          <Route path="orders/:id" element={<OrderDetail />} />
          <Route path="market" element={<MarketPrices />} />
          <Route path="verification" element={<BuyerVerification />} />
          {Shared()}
        </Route>

        <Route path="/admin" element={<RequireRole role="admin"><Layout /></RequireRole>}>
          <Route index element={<AdminDashboard />} />
          <Route path="verifications" element={<AdminVerifications />} />
          <Route path="users" element={<AdminUsers />} />
          <Route path="listings" element={<AdminListings />} />
          <Route path="orders" element={<AdminOrders />} />
          <Route path="orders/:id" element={<OrderDetail />} />
          <Route path="crops" element={<AdminCrops />} />
          <Route path="knowledge" element={<AdminKnowledge />} />
          <Route path="system" element={<AdminSystem />} />
          <Route path="audit" element={<AdminAudit />} />
          {Shared()}
        </Route>

        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </I18nProvider>
  );
}
