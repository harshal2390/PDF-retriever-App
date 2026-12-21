import { CheckIcon, Monitor, Moon, Sun } from 'lucide-react';
import { useTheme } from 'next-themes';
import { useState } from 'react';

import { Button } from '@/components/ui/button';
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from '@/components/ui/card';
import { useGetMeQuery } from '@/features/auth/authApi';
import { MODEL_STORAGE_KEY, useGetModelsQuery } from '@/features/chats/chatsApi';
import { cn } from '@/lib/utils';

const THEMES = [
  { value: 'light', label: 'Light', icon: Sun },
  { value: 'dark', label: 'Dark', icon: Moon },
  { value: 'system', label: 'System', icon: Monitor },
];

/** Default answer model and theme (both saved in this browser only), and account details. */
export default function SettingsPage() {
  const { data: user } = useGetMeQuery();
  const { theme, setTheme } = useTheme();
  const { data: modelList } = useGetModelsQuery();
  const [savedModel, setSavedModel] = useState(() => localStorage.getItem(MODEL_STORAGE_KEY));
  const activeModel =
    savedModel && modelList?.models.includes(savedModel) ? savedModel : modelList?.default;

  return (
    <div className="mx-auto grid max-w-2xl gap-6 p-6 md:p-10">
      <h1 className="text-2xl font-semibold tracking-tight">Settings</h1>

      <Card>
        <CardHeader>
          <CardTitle>Answer model</CardTitle>
          <CardDescription>
            Used for new questions. You can also switch it in the question box. Saved in this
            browser.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-2">
          {modelList?.models.map((name) => (
            <button
              key={name}
              type="button"
              onClick={() => {
                localStorage.setItem(MODEL_STORAGE_KEY, name);
                setSavedModel(name);
              }}
              aria-pressed={name === activeModel}
              className={cn(
                'flex items-center justify-between rounded-lg border px-3 py-2 text-left text-sm transition-colors hover:bg-muted',
                name === activeModel && 'border-primary/60 bg-primary/5',
              )}
            >
              <span>
                {name}
                {name === modelList.default && (
                  <span className="ml-2 text-xs text-muted-foreground">default</span>
                )}
              </span>
              {name === activeModel && <CheckIcon className="size-4 text-primary" />}
            </button>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Appearance</CardTitle>
          <CardDescription>Saved in this browser.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-wrap gap-2">
          {THEMES.map(({ value, label, icon: Icon }) => (
            <Button
              key={value}
              variant={theme === value ? 'default' : 'outline'}
              onClick={() => setTheme(value)}
              aria-pressed={theme === value}
            >
              <Icon /> {label}
            </Button>
          ))}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Account</CardTitle>
        </CardHeader>
        <CardContent className="grid gap-1 text-sm">
          <p>
            <span className="text-muted-foreground">Name:</span> {user?.name}
          </p>
          <p>
            <span className="text-muted-foreground">Email:</span> {user?.email}
          </p>
        </CardContent>
      </Card>
    </div>
  );
}
