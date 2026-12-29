/**
 * The store's actions on the providers, their models and the catalogue, and each provider's saves in their order. Beside
 * the main store (`state/store.ts` is at its size limit), as `settings.ts` is.
 */
import type { StoreApi } from 'zustand'
import { api } from '../api/client'
import type {
  Availability,
  CatalogueDraft,
  CatalogueFill,
  CatalogueUpdate,
  LocalServer,
  LocalServerConfig,
  FilledProvider,
  FillAll,
  FirstRun,
  Project,
  TierOrder,
  Tiers,
  ModelFacts,
  Suggestion,
  Provider,
  ProviderTest,
} from '../api/types'
import type { OfferedModels } from '../models/ModelNameInput'
import type { ModelChange, NewProvider, ProviderChange } from '../models/ModelsPage'
import type { AppStore } from './store'

export interface ProviderActions {
  /** How the providers stand, for the first steps (`app/api/first_run.py`); null: not read yet. */
  firstRun: FirstRun | null
  /** The first steps asked for (Help, the message box, a failed answer): shown even when done or hidden before. */
  stepsAgain: boolean
  /** Reads it. The server may make a ready CLI a fresh install's default as it does: the list and /health follow. */
  loadFirstRun(): Promise<void>
  /** A terminal opened on this computer with a provider's CLI's own sign-in. Throws ApiError (409: none can be). */
  openSignIn(providerId: string): Promise<void>
  /** A new, empty folder made where `firstRun` says, and opened as a project. Throws ApiError. */
  newFolder(name: string): Promise<Project>
  loadProviders(): Promise<void>
  /** Provider edits; each throws ApiError with the server's reason. */
  createProvider(values: NewProvider): Promise<string>
  saveProvider(providerId: string, values: ProviderChange): Promise<void>
  /** One model of a provider's list changed, by what is given alone: every other row stays as it is kept now. */
  saveModel(providerId: string, model: ModelChange): Promise<void>
  deleteProvider(providerId: string): Promise<void>
  makeDefaultProvider(providerId: string): Promise<void>
  testProvider(providerId: string, run?: boolean): Promise<ProviderTest>
  /** Model names a provider can offer; never throws for a provider that lists none. */
  providerModels(providerId: string): Promise<OfferedModels>
  /** A team guide proposed from the catalogue; nothing is saved. Throws ApiError. */
  fillFromCatalogue(providerId: string): Promise<CatalogueFill>
  /** The same for a provider not added yet: the catalogue only. Throws ApiError. */
  fillNewFromCatalogue(draft: CatalogueDraft): Promise<CatalogueFill>
  /** Whether each model can be used now; runs no model. `free`: only whether a CLI's command is here; `again`: a CLI's own list read again. Throws ApiError. */
  availability(providerId: string, free?: boolean, again?: boolean): Promise<Availability>
  /** What is known of a model on a provider: the one being picked. Throws ApiError. */
  modelFacts(providerId: string, model: string): Promise<ModelFacts>
  /** For a provider not added yet: the catalogue's names, a service's address and key name. Throws ApiError. */
  suggest(kind: string, baseUrl: string | null): Promise<Suggestion>
  /** Downloads models.dev's list and keeps it as the catalogue: only ever the user's button. Throws ApiError. */
  updateCatalogue(): Promise<CatalogueUpdate>
  /** Which catalogue is read: its date and counts. Throws ApiError. */
  catalogue(): Promise<CatalogueUpdate>
  /** "Keep the catalogue fresh": downloaded again at the start once a week old. Throws ApiError. */
  keepCatalogueFresh(on: boolean): Promise<CatalogueUpdate>
  /** The model server on this machine: how it is and what it printed. Throws ApiError. */
  localServer(): Promise<LocalServer>
  /** Only ever the user's buttons: its program and arguments kept (when given), then it is started, stopped or started anew. Throws ApiError. */
  runLocalServer(action: 'start' | 'stop' | 'restart', config?: LocalServerConfig): Promise<LocalServer>
  /** Every provider's tiers proposed from the catalogue; nothing is saved. Throws ApiError. */
  fillAll(): Promise<FillAll>
  /** The proposal as the user left it, saved in one go. Throws ApiError. */
  saveFillAll(providers: FilledProvider[]): Promise<void>
  /** Each tier's models in the order they are tried. Throws ApiError. */
  tiers(): Promise<Tiers>
  /** That order as the user set it; the same models as now, each once. Throws ApiError. */
  saveTiers(order: TierOrder): Promise<Tiers>
}

// Each provider's saves, one after another, its list read back before the next is sent: a save sends the whole model
// list, so two at once could put the older list over the newer on the server or on the page.
const providerSaves = new Map<string, Promise<unknown>>()

// The reading under way: whoever asks meanwhile waits for it.
let firstRunRead: Promise<void> | null = null

/** None of an earlier page's saves is waited for (`resetStoreForTests`). */
export const forgetProviderSaves = () => {
  providerSaves.clear()
  firstRunRead = null
}

export function providerActions(
  set: StoreApi<AppStore>['setState'],
  get: StoreApi<AppStore>['getState'],
): ProviderActions {
  /** A provider's change, sent once those before it have landed and its list was read back. */
  function inProviderQueue(providerId: string, path: string, values: object): Promise<void> {
    // shortcut: no request times out (api/client.ts), so a save never answered holds the later ones; add one if seen.
    const saved = (providerSaves.get(providerId) ?? Promise.resolve()).then(async () => {
      await api.patch(path, values)
      await get().loadProviders()
      void get().loadHealth()
    })
    providerSaves.set(
      providerId,
      saved.catch(() => {}),
    )
    return saved
  }

  async function readFirstRun() {
    // (One that fails says nothing of the providers: the steps then go by /health alone.)
    const told = await api
      .post<FirstRun>('/first-steps')
      .catch((): FirstRun => ({ providers: [], only_seeded: false, make_in: '' }))
    if (told.providers[0] && told.providers[0].id !== get().providers[0]?.id) await get().loadProviders()
    await get().loadHealth()
    set({ firstRun: told })
  }

  return {
    firstRun: null,
    stepsAgain: false,

    loadFirstRun() {
      const mine = (firstRunRead ??= readFirstRun().finally(() => {
        if (firstRunRead === mine) firstRunRead = null
      }))
      return mine
    },

    openSignIn: providerId => api.post(`/first-steps/sign-in/${providerId}`),

    async newFolder(name) {
      const project = await api.post<Project>('/first-steps/folder', { name })
      // (That its history began with nothing in it is no news; why it did not begin is.)
      const git = project.git_start && !project.git_start.includes(' committed 0 files ') ? project.git_start : null
      const said = git ? { project: project.id, said: git } : null
      // (One listed already, whose folder was deleted by hand and is made again, is answered as it is.)
      set(s => ({ projects: [...s.projects.filter(one => one.id !== project.id), project], gitSaid: said }))
      return project
    },

    async loadProviders() {
      set({ providers: await api.get<Provider[]>('/providers') })
    },

    async createProvider(values) {
      const { id } = await api.post<Provider>('/providers', values)
      await get().loadProviders()
      return id
    },

    saveProvider: (providerId, values) => inProviderQueue(providerId, `/providers/${providerId}`, values),

    saveModel: (providerId, model) => inProviderQueue(providerId, `/providers/${providerId}/model`, model),

    async deleteProvider(providerId) {
      await api.delete(`/providers/${providerId}`)
      // Roles and the open conversation may have pointed at it.
      await Promise.all([get().loadProviders(), get().loadRoles()])
      const id = get().conv?.conversation.id
      if (id) await get().openConversation(id)
      void get().loadHealth()
    },

    async makeDefaultProvider(providerId) {
      await api.post(`/providers/${providerId}/default`)
      await get().loadProviders()
      void get().loadHealth()
    },

    async testProvider(providerId, run = false) {
      return api.post<ProviderTest>(`/providers/${providerId}/test${run ? '?run=true' : ''}`)
    },

    async providerModels(providerId) {
      return api.get<OfferedModels>(`/providers/${providerId}/models`)
    },

    async fillFromCatalogue(providerId) {
      return api.post<CatalogueFill>(`/providers/${providerId}/fill-from-catalogue`)
    },

    async fillNewFromCatalogue(draft) {
      return api.post<CatalogueFill>('/providers/fill-from-catalogue', draft)
    },

    async availability(providerId, free = false, again = false) {
      const asked = free ? '?free=true' : again ? '?again=true' : ''
      return api.get<Availability>(`/providers/${providerId}/availability${asked}`)
    },

    async modelFacts(providerId, model) {
      return api.get<ModelFacts>(`/providers/${providerId}/model-facts?model=${encodeURIComponent(model)}`)
    },

    async suggest(kind, baseUrl) {
      return api.post<Suggestion>('/providers/suggest', { kind, base_url: baseUrl })
    },

    async updateCatalogue() {
      return api.post<CatalogueUpdate>('/catalog/update')
    },

    async catalogue() {
      return api.get<CatalogueUpdate>('/catalog')
    },

    async keepCatalogueFresh(on) {
      return api.put<CatalogueUpdate>('/catalog/fresh', { keep_fresh: on })
    },

    async localServer() {
      return api.get<LocalServer>('/local-server')
    },

    async runLocalServer(action, config) {
      if (config) await api.put<LocalServer>('/local-server', config)
      return api.post<LocalServer>(`/local-server/${action}`)
    },

    async fillAll() {
      return api.post<FillAll>('/providers/fill-all')
    },

    async saveFillAll(providers) {
      set({ providers: await api.post<Provider[]>('/providers/fill-all/save', { providers }) })
    },
    tiers: () => api.get<Tiers>('/tiers'),
    saveTiers: order => api.put<Tiers>('/tiers', order),
  }
}
