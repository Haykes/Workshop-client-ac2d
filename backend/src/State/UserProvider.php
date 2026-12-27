<?php

namespace App\State;

use ApiPlatform\Metadata\Operation;
use ApiPlatform\State\ProviderInterface;
use App\ApiResource\UserResource;
use App\Entity\User;
use Doctrine\ORM\EntityManagerInterface;

/** @implements ProviderInterface<UserResource> */
readonly class UserProvider implements ProviderInterface
{
    public function __construct(private EntityManagerInterface $entityManager) {}

    /** @return UserResource|array<int, UserResource>|null */
    public function provide(Operation $operation, array $uriVariables = [], array $context = []): array|UserResource|null
    {
        if (isset($uriVariables['id'])) {
            $user = $this->entityManager->getRepository(User::class)->find($uriVariables['id']);
            return $user !== null ? UserResource::fromEntity($user) : null;
        }

        $users = $this->entityManager->getRepository(User::class)->findAll();

        return array_map(static fn(User $user) => UserResource::fromEntity($user), $users);
    }
}
