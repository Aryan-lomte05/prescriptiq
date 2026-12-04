// Lazy loaders for every screen except Home. Calling one early (on hover, focus,
// or idle) preloads that screen so the tap feels instant.
export const screens = {
  check: () => import('./Check.jsx'),
  result: () => import('./Result.jsx'),
  history: () => import('./History.jsx'),
  profile: () => import('./Profile.jsx'),
  about: () => import('./About.jsx'),
  notFound: () => import('./NotFound.jsx'),
}
