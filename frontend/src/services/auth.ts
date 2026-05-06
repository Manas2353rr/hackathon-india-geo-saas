/**
 * Authentication service - manages user accounts and sessions.
 * 
 * In production, this would call a real backend auth API.
 * For now, uses localStorage to simulate user registration and login.
 */

export interface User {
  email: string;
  name: string;
  password: string; // In production: NEVER store plain passwords
  createdAt: string;
}

const USERS_KEY = 'igsp_users';
const SESSION_KEY = 'igsp_session';

// Get all registered users
function getUsers(): User[] {
  const data = localStorage.getItem(USERS_KEY);
  return data ? JSON.parse(data) : [];
}

// Save users to storage
function saveUsers(users: User[]): void {
  localStorage.setItem(USERS_KEY, JSON.stringify(users));
}

/**
 * Register a new user account.
 * Returns error message if registration fails, null on success.
 */
export function registerUser(name: string, email: string, password: string): string | null {
  const users = getUsers();

  // Check if email already exists
  if (users.find((u) => u.email.toLowerCase() === email.toLowerCase())) {
    return 'An account with this email already exists.';
  }

  // Validate
  if (!name.trim()) return 'Name is required.';
  if (!email.trim() || !email.includes('@')) return 'Valid email is required.';
  if (password.length < 6) return 'Password must be at least 6 characters.';

  // Create user
  users.push({
    email: email.toLowerCase().trim(),
    name: name.trim(),
    password, // In production: hash this
    createdAt: new Date().toISOString(),
  });

  saveUsers(users);
  return null;
}

/**
 * Login with email and password.
 * Returns error message if login fails, null on success.
 */
export function loginUser(email: string, password: string): string | null {
  const users = getUsers();

  const user = users.find(
    (u) => u.email.toLowerCase() === email.toLowerCase().trim()
  );

  if (!user) {
    return 'No account found with this email. Please sign up first.';
  }

  if (user.password !== password) {
    return 'Incorrect password. Please try again.';
  }

  // Create session
  localStorage.setItem(SESSION_KEY, JSON.stringify({
    email: user.email,
    name: user.name,
    loggedInAt: new Date().toISOString(),
  }));

  return null;
}

/**
 * Get current logged-in user session.
 */
export function getSession(): { email: string; name: string } | null {
  const data = localStorage.getItem(SESSION_KEY);
  return data ? JSON.parse(data) : null;
}

/**
 * Logout - clear session.
 */
export function logout(): void {
  localStorage.removeItem(SESSION_KEY);
}

/**
 * Check if user is logged in.
 */
export function isLoggedIn(): boolean {
  return getSession() !== null;
}

// Pre-seed a demo account on first load
(function seedDemoAccount() {
  const users = getUsers();
  if (!users.find((u) => u.email === 'demo@indiageo.com')) {
    users.push({
      email: 'demo@indiageo.com',
      name: 'Demo User',
      password: 'demo1234',
      createdAt: new Date().toISOString(),
    });
    saveUsers(users);
  }
})();
