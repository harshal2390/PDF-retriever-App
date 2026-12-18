import { useForm } from 'react-hook-form';
import { Link } from 'react-router';
import { toast } from 'sonner';
import { useAppDispatch } from '@/app/store';
import { Button } from '@/components/ui/button';
import { Input } from '@/components/ui/input';
import { Label } from '@/components/ui/label';
import type { ApiError } from '@/lib/axios';
import { authApi, useRegisterMutation, type RegisterRequest } from './authApi';
import { loggedIn } from './authSlice';

export default function RegisterPage() {
  const dispatch = useAppDispatch();
  const [registerUser, { isLoading }] = useRegisterMutation();
  const {
    register,
    handleSubmit,
    setError,
    formState: { errors },
  } = useForm<RegisterRequest>();

  const onSubmit = handleSubmit(async (values) => {
    try {
      const { token, user } = await registerUser(values).unwrap();
      dispatch(authApi.util.upsertQueryData('getMe', undefined, user));
      dispatch(loggedIn(token)); // GuestRoute now redirects to the dashboard
      toast.success(`Welcome to DocuMind, ${user.name.split(' ')[0]}!`);
    } catch (error) {
      const { message, fieldErrors } = error as ApiError;
      // Show the backend's field messages (e.g. "Already registered") under the inputs.
      for (const [field, fieldMessage] of Object.entries(fieldErrors)) {
        if (field === 'name' || field === 'email' || field === 'password') {
          setError(field, { message: fieldMessage });
        }
      }
      toast.error(message);
    }
  });

  return (
    <>
      <h1 className="text-2xl font-semibold tracking-tight">Create your account</h1>
      <p className="mt-1 text-sm text-muted-foreground">
        Upload documents and get answers with sources.
      </p>

      <form onSubmit={onSubmit} noValidate className="mt-8 space-y-5">
        <div className="space-y-2">
          <Label htmlFor="name">Name</Label>
          <Input
            id="name"
            autoComplete="name"
            aria-invalid={!!errors.name}
            {...register('name', {
              required: 'Name is required',
              maxLength: { value: 100, message: 'Use at most 100 characters' },
            })}
          />
          {errors.name && <p className="text-sm text-destructive">{errors.name.message}</p>}
        </div>

        <div className="space-y-2">
          <Label htmlFor="email">Email</Label>
          <Input
            id="email"
            type="email"
            autoComplete="email"
            placeholder="you@example.com"
            aria-invalid={!!errors.email}
            {...register('email', {
              required: 'Email is required',
              pattern: { value: /^\S+@\S+\.\S+$/, message: 'Enter a valid email' },
            })}
          />
          {errors.email && <p className="text-sm text-destructive">{errors.email.message}</p>}
        </div>

        <div className="space-y-2">
          <Label htmlFor="password">Password</Label>
          <Input
            id="password"
            type="password"
            autoComplete="new-password"
            aria-invalid={!!errors.password}
            {...register('password', {
              required: 'Password is required',
              minLength: { value: 8, message: 'Use at least 8 characters' },
              maxLength: { value: 72, message: 'Use at most 72 characters' },
            })}
          />
          {errors.password && <p className="text-sm text-destructive">{errors.password.message}</p>}
        </div>

        <Button type="submit" size="lg" className="w-full" disabled={isLoading}>
          {isLoading ? 'Creating account…' : 'Create account'}
        </Button>
      </form>

      <p className="mt-6 text-center text-sm text-muted-foreground">
        Already have an account?{' '}
        <Link
          to="/login"
          className="font-medium text-foreground underline-offset-4 hover:underline"
        >
          Log in
        </Link>
      </p>
    </>
  );
}
