import { test, expect } from '@playwright/test';

test('a guest has no authenticated session', async ({ request }) => {
  const response = await request.get('/api/auth/me');
  expect(response.status()).toBe(401);
  expect(await response.json()).toMatchObject({ authenticated: false });
});

test('rejects invalid login data before querying the database', async ({ request }) => {
  const response = await request.post('/api/auth/login', { data: { email: [] } });
  expect(response.status()).toBe(400);
});
