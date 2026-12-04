import { createBrowserRouter } from 'react-router-dom'
import Layout from './components/Layout.jsx'
import Home from './screens/Home.jsx'

import { screens } from './screens/load.js'

// Home ships in the main bundle; every other screen loads when first visited.
const lazy = (load) => async () => ({ Component: (await load()).default })

export const router = createBrowserRouter([
  {
    element: <Layout />,
    children: [
      { index: true, element: <Home /> },
      { path: 'check', lazy: lazy(screens.check) },
      { path: 'c/:id', lazy: lazy(screens.result) },
      { path: 'history', lazy: lazy(screens.history) },
      { path: 'sensitivities', lazy: lazy(screens.profile) },
      { path: 'about', lazy: lazy(screens.about) },
      { path: '*', lazy: lazy(screens.notFound) },
    ],
  },
])
