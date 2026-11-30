import type { ModalStore } from '@skeletonlabs/skeleton';

let modal: ModalStore;
// The page's modal store, set once by the root layout
export const use_modal = (store: ModalStore) => (modal = store);

// A yes/no question in the page's own modal, true when confirmed (closing it is a no)
export const ask = (title: string, body = '') =>
	new Promise<boolean>((resolve) =>
		modal.trigger({ type: 'confirm', title, body, response: (r?: boolean) => resolve(r === true) })
	);
