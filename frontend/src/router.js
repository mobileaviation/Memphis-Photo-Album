import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from './stores/auth'
import { watch } from 'vue'
import { locale, t } from './i18n'

const routes = [
  {
    path: '/face-people',
    name: 'face-people',
    component: () => import('./views/FacePeopleView.vue'),
    meta: { admin: true, title: 'Face labels and references' },
  },
  {
    path: '/activate',
    name: 'activate',
    component: () => import('./views/ActivateView.vue'),
    meta: { public: true, title: 'Activate account' },
  },
  {
    path: '/login',
    name: 'login',
    component: () => import('./views/LoginView.vue'),
    meta: { public: true },
  },
  {
    path: '/',
    name: 'home',
    redirect: () => ({ name: 'albums' }),
  },
  {
    path: '/albums',
    name: 'albums',
    component: () => import('./views/AlbumsView.vue'),
    meta: { admin: true, title: 'Albums' },
  },
  {
    path: '/album/:id',
    name: 'album',
    component: () => import('./views/AlbumView.vue'),
    meta: { title: 'Album' },
  },
  {
    path: '/users',
    name: 'users',
    component: () => import('./views/UsersView.vue'),
    meta: { admin: true, title: 'People' },
  },
  {
    path: '/account',
    name: 'account',
    component: () => import('./views/AccountView.vue'),
    meta: { title: 'Account' },
  },
  {
    path: '/imports/piwigo',
    name: 'piwigo-import',
    component: () => import('./views/PiwigoImportView.vue'),
    meta: { admin: true, title: 'Piwigo import' },
  },
  {
    path: '/:pathMatch(.*)*',
    name: 'not-found',
    component: () => import('./views/NotFoundView.vue'),
    meta: { title: 'Not found' },
  },
]

const router = createRouter({
  history: createWebHistory(import.meta.env.BASE_URL),
  routes,
  scrollBehavior(to, from, savedPosition) {
    return savedPosition || { top: 0 }
  },
})

function homeFor(auth) {
  if (auth.isAdmin) return { name: 'albums' }
  if (auth.albumId) return { name: 'album', params: { id: auth.albumId } }
  return { name: 'account' }
}

router.beforeEach(async (to) => {
  const auth = useAuthStore()

  if (to.meta.public) {
    if (to.name === 'login' && auth.isAuthenticated) {
      return homeFor(auth)
    }
    return true
  }

  if (!auth.isAuthenticated) {
    return { name: 'login', query: { redirect: to.fullPath } }
  }

  if (!auth.user) {
    try {
      await auth.fetchMe()
    } catch {
      auth.logout()
      return { name: 'login' }
    }
  }

  if (to.name === 'home') {
    return homeFor(auth)
  }

  if (to.meta.admin && !auth.isAdmin) {
    return homeFor(auth)
  }

  if (to.name === 'album' && !auth.isAdmin && Number(to.params.id) !== Number(auth.albumId)) {
    return homeFor(auth)
  }

  return true
})

function updateTitle(to) {
  document.title = to.meta.title
    ? `${t(to.meta.title)} · MeMenTos`
    : 'MeMenTos'
}
router.afterEach(updateTitle)
watch(locale, () => updateTitle(router.currentRoute.value))

export default router
