const QUEUE_KEY = 'cyclesafe:pending-reports';

const read = () => JSON.parse(localStorage.getItem(QUEUE_KEY) ?? '[]');
const write = (items) => localStorage.setItem(QUEUE_KEY, JSON.stringify(items));

export function enqueue(report) {
  write([...read(), { ...report, queuedAt: new Date().toISOString() }]);
}

export const pendingCount = () => read().length;

export async function flush(send) {
  const remaining = [];
  let sent = 0;
  for (const { queuedAt, ...report } of read()) {
    try {
      await send(report);
      sent += 1;
    } catch (err) {
      if (err.isNetworkError) remaining.push({ ...report, queuedAt });
      else console.warn('Dropping rejected offline report', err);
    }
  }
  write(remaining);
  return sent;
}
