import { BrowserRouter, Route, Routes } from "react-router-dom";
import { AuthProvider, RequireRole } from "./lib/auth";
import BookletCatalogPage from "./pages/BookletCatalogPage";
import BookletReadPage from "./pages/BookletReadPage";
import CatalogPage from "./pages/CatalogPage";
import CoursePage from "./pages/CoursePage";
import ExamPage from "./pages/ExamPage";
import NavBar from "./components/NavBar";
import ForgotPasswordPage from "./pages/ForgotPasswordPage";
import HomePage from "./pages/HomePage";
import InstructorBookletsPage from "./pages/InstructorBookletsPage";
import InstructorCoursesPage from "./pages/InstructorCoursesPage";
import CourseEditorPage from "./pages/CourseEditorPage";
import InstructorSessionsPage from "./pages/InstructorSessionsPage";
import InvitePage from "./pages/InvitePage";
import LoginPage from "./pages/LoginPage";
import ProfilePage from "./pages/ProfilePage";
import QuizBuilderPage from "./pages/QuizBuilderPage";
import QuizGradingPage from "./pages/QuizGradingPage";
import ResetPasswordPage from "./pages/ResetPasswordPage";
import SessionPage from "./pages/SessionPage";

const STAFF = ["instructor", "assistant", "admin"];

export default function App() {
  return (
    <AuthProvider>
      <BrowserRouter>
        <NavBar />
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
      </BrowserRouter>
    </AuthProvider>
  );
}
