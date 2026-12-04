import { lazy, Suspense } from "react";
import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AuthProvider, RequireRole } from "./lib/auth";
import NavBar from "./components/NavBar";

const STAFF = ["instructor", "assistant", "admin"];

const BookletCatalogPage = lazy(() => import("./pages/BookletCatalogPage"));
const BookletReadPage = lazy(() => import("./pages/BookletReadPage"));
const CatalogPage = lazy(() => import("./pages/CatalogPage"));
const CoursePage = lazy(() => import("./pages/CoursePage"));
const CoursePlayerPage = lazy(() => import("./pages/CoursePlayerPage"));
const MyCoursesPage = lazy(() => import("./pages/MyCoursesPage"));
const AdminOverviewPage = lazy(() => import("./pages/AdminOverviewPage"));
const AdminCategoriesPage = lazy(() => import("./pages/AdminCategoriesPage"));
const AdminCoursesPage = lazy(() => import("./pages/AdminCoursesPage"));
const AdminSettingsPage = lazy(() => import("./pages/AdminSettingsPage"));
const AdminAuditPage = lazy(() => import("./pages/AdminAuditPage"));
const AdminUsersPage = lazy(() => import("./pages/AdminUsersPage"));
const InstructorReportsPage = lazy(
  () => import("./pages/InstructorReportsPage"),
);
const ExamPage = lazy(() => import("./pages/ExamPage"));
const ForgotPasswordPage = lazy(() => import("./pages/ForgotPasswordPage"));
const HomePage = lazy(() => import("./pages/HomePage"));
const InstructorBookletsPage = lazy(
  () => import("./pages/InstructorBookletsPage"),
);
const InstructorCoursesPage = lazy(
  () => import("./pages/InstructorCoursesPage"),
);
const CourseEditorPage = lazy(() => import("./pages/CourseEditorPage"));
const InstructorSessionsPage = lazy(
  () => import("./pages/InstructorSessionsPage"),
);
const InvitePage = lazy(() => import("./pages/InvitePage"));
const LoginPage = lazy(() => import("./pages/LoginPage"));
const ProfilePage = lazy(() => import("./pages/ProfilePage"));
const QuizBuilderPage = lazy(() => import("./pages/QuizBuilderPage"));
const QuizGradingPage = lazy(() => import("./pages/QuizGradingPage"));
const ResetPasswordPage = lazy(() => import("./pages/ResetPasswordPage"));
const SessionPage = lazy(() => import("./pages/SessionPage"));

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <NavBar />
        <Suspense fallback={<p style={{ padding: 16 }}>Loading…</p>}>
          <Routes>
            <Route path="/login" element={<LoginPage />} />
            <Route path="/invite/:token" element={<InvitePage />} />
            <Route path="/forgot-password" element={<ForgotPasswordPage />} />
            <Route
              path="/reset-password/:token"
              element={<ResetPasswordPage />}
            />
            <Route
              path="/profile"
              element={
                <RequireRole>
                  <ProfilePage />
                </RequireRole>
              }
            />
            <Route path="/courses" element={<CatalogPage />} />
            <Route path="/courses/:slug" element={<CoursePage />} />
            <Route
              path="/my-courses"
              element={
                <RequireRole>
                  <MyCoursesPage />
                </RequireRole>
              }
            />
            <Route
              path="/learn/:courseId"
              element={
                <RequireRole>
                  <CoursePlayerPage />
                </RequireRole>
              }
            />
            <Route
              path="/learn/:courseId/lessons/:lessonId"
              element={
                <RequireRole>
                  <CoursePlayerPage />
                </RequireRole>
              }
            />
            <Route
              path="/admin"
              element={
                <RequireRole roles={["admin"]}>
                  <AdminOverviewPage />
                </RequireRole>
              }
            />
            <Route
              path="/admin/users"
              element={
                <RequireRole roles={["admin"]}>
                  <AdminUsersPage />
                </RequireRole>
              }
            />
            <Route
              path="/admin/categories"
              element={
                <RequireRole roles={["admin"]}>
                  <AdminCategoriesPage />
                </RequireRole>
              }
            />
            <Route
              path="/admin/courses"
              element={
                <RequireRole roles={["admin"]}>
                  <AdminCoursesPage />
                </RequireRole>
              }
            />
            <Route
              path="/admin/settings"
              element={
                <RequireRole roles={["admin"]}>
                  <AdminSettingsPage />
                </RequireRole>
              }
            />
            <Route
              path="/admin/audit"
              element={
                <RequireRole roles={["admin"]}>
                  <AdminAuditPage />
                </RequireRole>
              }
            />
            <Route
              path="/instructor/courses/:id/reports"
              element={
                <RequireRole roles={STAFF}>
                  <InstructorReportsPage />
                </RequireRole>
              }
            />
            <Route
              path="/sessions/:id"
              element={
                <RequireRole>
                  <SessionPage />
                </RequireRole>
              }
            />
            <Route
              path="/booklets"
              element={
                <RequireRole>
                  <BookletCatalogPage />
                </RequireRole>
              }
            />
            <Route
              path="/booklets/:id"
              element={
                <RequireRole>
                  <BookletReadPage />
                </RequireRole>
              }
            />
            <Route
              path="/instructor/courses"
              element={
                <RequireRole roles={STAFF}>
                  <InstructorCoursesPage />
                </RequireRole>
              }
            />
            <Route
              path="/instructor/courses/:id"
              element={
                <RequireRole roles={STAFF}>
                  <CourseEditorPage />
                </RequireRole>
              }
            />
            <Route
              path="/instructor/courses/:id/sessions"
              element={
                <RequireRole roles={STAFF}>
                  <InstructorSessionsPage />
                </RequireRole>
              }
            />
            <Route
              path="/quizzes/:lessonId"
              element={
                <RequireRole>
                  <ExamPage />
                </RequireRole>
              }
            />
            <Route
              path="/instructor/quizzes/:lessonId"
              element={
                <RequireRole roles={STAFF}>
                  <QuizBuilderPage />
                </RequireRole>
              }
            />
            <Route
              path="/instructor/quizzes/:lessonId/grading"
              element={
                <RequireRole roles={STAFF}>
                  <QuizGradingPage />
                </RequireRole>
              }
            />
            <Route
              path="/instructor/booklets"
              element={
                <RequireRole roles={STAFF}>
                  <InstructorBookletsPage />
                </RequireRole>
              }
            />
            <Route
              path="/"
              element={
                <RequireRole>
                  <HomePage />
                </RequireRole>
              }
            />
          </Routes>
        </Suspense>
      </BrowserRouter>
    </AuthProvider>
  );
}
