import { useNavigate, useParams } from 'react-router-dom'
import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, Loader2, RefreshCw, Plus } from 'lucide-react'
import { Button } from '@/components/ui/button'
import {
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
} from '@/components/ui/card'
import { getDiary, regenerateDiaryEntry, createDiaryEntry, type DiaryEntryResponse } from '@/lib/api'

function statusLabel(status: string) {
  switch (status) {
    case 'draft':
      return 'Черновик'
    case 'planning':
      return 'Планирование'
    case 'generating':
      return 'Генерация'
    case 'completed':
      return 'Готов'
    case 'failed':
      return 'Ошибка'
    default:
      return status
  }
}

function entryStatusLabel(status: string) {
  switch (status) {
    case 'pending_text':
      return 'Ожидание текста'
    case 'text_done':
      return 'Текст готов'
    case 'pending_image':
      return 'Ожидание картинки'
    case 'completed':
      return 'Готово'
    case 'failed':
      return 'Ошибка текста'
    case 'failed_image':
      return 'Картинка недоступна'
    default:
      return status
  }
}

export function DiaryPage() {
  const { diaryId } = useParams<{ diaryId: string }>()
  const navigate = useNavigate()
  const queryClient = useQueryClient()
  const { data: diary, isLoading, error, refetch, isFetching } = useQuery({
    queryKey: ['diary', diaryId],
    queryFn: () => getDiary(diaryId!),
    enabled: !!diaryId,
  })

  const regenerateMutation = useMutation({
    mutationFn: ({ entryId }: { entryId: string }) =>
      regenerateDiaryEntry(diaryId!, entryId),
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ['diary', diaryId] })
    },
  })

  const createEntryMutation = useMutation({
    mutationFn: () => {
      if (!diary) {
        throw new Error('Дневник не загружен')
      }
      return createDiaryEntry({
        book_id: diary.book_id,
        character_id: diary.character_id,
      })
    },
    onSuccess: (response) => {
      // Optimistically add skeleton entry to cache
      if (diary && response.entry_id) {
        const skeletonEntry: DiaryEntryResponse = {
          id: response.entry_id,
          order_index: diary.entries.length + 1,
          event_title: 'Генерация...',
          text_content: null,
          image_url: null,
          status: 'pending_text',
        }
        queryClient.setQueryData(['diary', diaryId], {
          ...diary,
          entries: [...diary.entries, skeletonEntry],
          status: 'generating',
        })
      }
      // Invalidate to refetch
      queryClient.invalidateQueries({ queryKey: ['diary', diaryId] })
    },
  })

  if (!diaryId) {
    return (
      <div className="min-h-screen p-6">
        <p className="text-muted-foreground">Не указан дневник.</p>
        <Button variant="link" onClick={() => navigate('/')}>
          На дашборд
        </Button>
      </div>
    )
  }

  if (isLoading || !diary) {
    return (
      <div className="min-h-screen p-6 flex items-center justify-center">
        <Loader2 className="size-8 animate-spin text-muted-foreground" />
      </div>
    )
  }

  if (error) {
    return (
      <div className="min-h-screen p-6">
        <p className="text-destructive">
          {error instanceof Error ? error.message : 'Ошибка загрузки дневника'}
        </p>
        <Button variant="link" onClick={() => navigate('/')}>
          На дашборд
        </Button>
      </div>
    )
  }

  const isGenerating =
    diary.status === 'planning' || diary.status === 'generating'

  return (
    <div className="min-h-screen p-6">
      <div className="flex gap-8 max-w-5xl mx-auto">
        <div className="flex-1 min-w-0 space-y-6">
          <Button
            variant="ghost"
            size="sm"
            className="gap-1 -ml-2"
            onClick={() => navigate(-1)}
          >
            <ArrowLeft className="size-4" />
            Назад
          </Button>

          <Card>
            <CardHeader>
              <div className="flex items-center justify-between gap-4">
                <div className="min-w-0">
                  <CardTitle>Дневник{diary.character_name ? ` — ${diary.character_name}` : ''}</CardTitle>
                  <CardDescription>
                    Статус: {statusLabel(diary.status)}
                  </CardDescription>
                </div>
                <div className="flex items-center gap-2 shrink-0">
                  <Button
                    variant="outline"
                    size="sm"
                    onClick={() => refetch()}
                    disabled={isFetching}
                    className="gap-1"
                  >
                    {isFetching ? (
                      <Loader2 className="size-4 animate-spin" />
                    ) : (
                      <RefreshCw className="size-4" />
                    )}
                    Обновить
                  </Button>
                  <Button
                    onClick={() => createEntryMutation.mutate()}
                    disabled={createEntryMutation.isPending}
                    className="gap-1"
                  >
                    {createEntryMutation.isPending ? (
                      <>
                        <Loader2 className="size-4 animate-spin" />
                        Создание…
                      </>
                    ) : (
                      <>
                        <Plus className="size-4" />
                        Добавить запись в дневник
                      </>
                    )}
                  </Button>
                </div>
              </div>
            </CardHeader>
          </Card>

          {diary.entries.length === 0 && isGenerating && (
            <p className="text-muted-foreground text-sm">
              Записи появятся после планирования сюжета.
            </p>
          )}

          <ul className="space-y-4">
          {diary.entries.map((entry) => (
            <li key={entry.id}>
              <Card>
                <CardHeader className="pb-2">
                  <div className="flex items-center justify-between gap-2">
                    <CardTitle className="text-base">
                      {entry.event_title}
                    </CardTitle>
                    <span className="text-xs text-muted-foreground shrink-0">
                      {entryStatusLabel(entry.status)}
                    </span>
                  </div>
                </CardHeader>
                <CardContent className="space-y-3">
                  {entry.text_content ? (
                    <p className="text-sm whitespace-pre-wrap">
                      {entry.text_content}
                    </p>
                  ) : (
                    <p className="text-sm text-muted-foreground italic">
                      Текст генерируется…
                    </p>
                  )}
                  {entry.image_url ? (
                    <img
                      src={entry.image_url}
                      alt={entry.event_title}
                      className="rounded-md border max-w-full h-auto max-h-64 object-cover"
                    />
                  ) : (
                    <div className="rounded-md border bg-muted/40 h-32 flex items-center justify-center">
                      {entry.status === 'failed_image' ? (
                        <div className="flex flex-col items-center gap-2">
                          <p className="text-sm text-muted-foreground">
                            Изображение недоступно
                          </p>
                          <Button
                            variant="outline"
                            size="sm"
                            disabled={
                              regenerateMutation.isPending ||
                              isGenerating
                            }
                            onClick={() =>
                              regenerateMutation.mutate({ entryId: entry.id })
                            }
                            className="gap-1"
                          >
                            {regenerateMutation.isPending &&
                            regenerateMutation.variables?.entryId === entry.id ? (
                              <Loader2 className="size-4 animate-spin" />
                            ) : (
                              <>
                                <RefreshCw className="size-4" />
                                Регенерировать картинку
                              </>
                            )}
                          </Button>
                        </div>
                      ) : (
                        <p className="text-sm text-muted-foreground">
                          {entry.status === 'completed'
                            ? 'Нет изображения'
                            : 'Ожидание картинки…'}
                        </p>
                      )}
                    </div>
                  )}
                </CardContent>
              </Card>
            </li>
          ))}
          </ul>
        </div>

        <aside className="w-[300px] shrink-0">
          <div className="sticky top-6">
            {diary.character_avatar_url ? (
              <img
                src={diary.character_avatar_url}
                alt={diary.character_name ?? 'Персонаж'}
                className="w-[300px] rounded-lg object-cover border"
              />
            ) : (
              <div
                className="w-[300px] aspect-[3/4] rounded-lg bg-muted border flex items-center justify-center text-muted-foreground text-6xl"
                aria-hidden
              >
                {diary.character_name?.charAt(0) ?? '?'}
              </div>
            )}
            {diary.character_name && (
              <p className="mt-2 text-center text-sm font-medium text-muted-foreground">
                {diary.character_name}
              </p>
            )}
          </div>
        </aside>
      </div>
    </div>
  )
}
