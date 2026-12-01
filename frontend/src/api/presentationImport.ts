import { api, unwrap } from './client'
import type { components } from './schema'
import type { Presentation } from './types'

/** Starting a presentation from an uploaded PowerPoint: the deck keeps its own design. */

export type ImportPresentationBody = components['schemas']['ImportPresentationRequest']

export function importPresentation(body: ImportPresentationBody): Promise<Presentation> {
  return unwrap(api.POST('/api/v1/ppt/presentation/import', { body }))
}

/** Adds presenter slides, filled from a template's layouts, to an imported deck. Its own slides stay as they are. */
export function addPresenterSlides(id: string, templateId: string, inserts: components['schemas']['PresenterInsert'][]): Promise<Presentation> {
  return unwrap(
    api.POST('/api/v1/ppt/presentation/{id}/presenter-slides', {
      params: { path: { id } },
      body: { template_id: templateId, inserts },
    }),
  )
}
