<?php

declare(strict_types=1);

namespace App\EventListener;

use App\Repository\UserRepository;
use Symfony\Component\EventDispatcher\Attribute\AsEventListener;
use Symfony\Component\HttpFoundation\JsonResponse;
use Symfony\Component\HttpKernel\Event\RequestEvent;
use Symfony\Component\HttpKernel\Event\ResponseEvent;

final readonly class ApiSessionListener
{
    public function __construct(private UserRepository $users) {}

    #[AsEventListener(priority: 6)]
    public function onRequest(RequestEvent $event): void
    {
        $request = $event->getRequest();
        if (!$request->attributes->has('_api_resource_class') || $request->isMethod('OPTIONS')) {
            return;
        }

        $id = $request->getSession()->get('user_id');
        $user = is_int($id) ? $this->users->find($id) : null;
        if ($user === null) {
            $event->setResponse(new JsonResponse(['message' => 'Connexion requise.'], 401));
            return;
        }
        if (!in_array('ROLE_ADMIN', $user->getRoles(), true)
            && !in_array('ROLE_TECHNICIAN', $user->getRoles(), true)) {
            $event->setResponse(new JsonResponse(['message' => 'Accès interdit.'], 403));
            return;
        }
        if ($request->attributes->get('_api_resource_class') === \App\ApiResource\UserResource::class
            && !in_array('ROLE_ADMIN', $user->getRoles(), true)) {
            $event->setResponse(new JsonResponse(['message' => 'Accès interdit.'], 403));
        }
    }

    #[AsEventListener(priority: -100)]
    public function onResponse(ResponseEvent $event): void
    {
        if (str_starts_with($event->getRequest()->getPathInfo(), '/api/')) {
            $event->getResponse()->headers->set('Cache-Control', 'private, no-store');
        }
    }
}
