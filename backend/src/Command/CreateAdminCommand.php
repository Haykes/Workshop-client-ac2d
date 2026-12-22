<?php

declare(strict_types=1);

namespace App\Command;

use App\Entity\Role;
use App\Entity\User;
use Doctrine\ORM\EntityManagerInterface;
use Symfony\Component\Console\Attribute\AsCommand;
use Symfony\Component\Console\Command\Command;
use Symfony\Component\Console\Input\InputInterface;
use Symfony\Component\Console\Output\OutputInterface;
use Symfony\Component\Console\Question\Question;
use Symfony\Component\PasswordHasher\Hasher\UserPasswordHasherInterface;

#[AsCommand(name: 'app:create-admin', description: 'Crée un administrateur local sans identifiants prédéfinis.')]
final class CreateAdminCommand extends Command
{
    public function __construct(
        private readonly EntityManagerInterface $em,
        private readonly UserPasswordHasherInterface $hasher,
    ) {
        parent::__construct();
    }

    protected function execute(InputInterface $input, OutputInterface $output): int
    {
        if (!$input->isInteractive()) {
            $output->writeln('Un terminal interactif est nécessaire.');
            return Command::FAILURE;
        }
        $questions = $this->getHelper('question');
        $email = trim((string) $questions->ask($input, $output, new Question('Adresse e-mail du compte local : ')));
        if (!filter_var($email, FILTER_VALIDATE_EMAIL) || strlen($email) > 255) {
            $output->writeln('Adresse invalide.');
            return Command::INVALID;
        }
        if ($this->em->getRepository(User::class)->findOneBy(['email' => $email])) {
            $output->writeln('Ce compte existe déjà. Aucun changement.');
            return Command::FAILURE;
        }
        $admin = $this->em->getRepository(Role::class)->findOneBy(['label' => 'ROLE_ADMIN']);
        if (!$admin) {
            $output->writeln('Appliquer les migrations avant de créer le compte.');
            return Command::FAILURE;
        }
        $question = (new Question('Mot de passe local (16 caractères minimum) : '))
            ->setHidden(true)
            ->setHiddenFallback(false);
        $password = (string) $questions->ask($input, $output, $question);
        if (mb_strlen($password) < 16 || strlen($password) > 72) {
            $output->writeln('Utiliser au moins 16 caractères et au maximum 72 octets.');
            return Command::INVALID;
        }
        $user = new User();
        $user->setFirstName('Compte');
        $user->setLastName('Local');
        $user->setEmail($email);
        $user->setPassword($this->hasher->hashPassword($user, $password));
        $user->addRole($admin);
        $this->em->persist($user);
        $this->em->flush();
        $output->writeln('Compte local créé.');
        return Command::SUCCESS;
    }
}
