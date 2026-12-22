<?php

declare(strict_types=1);

namespace DoctrineMigrations;

use Doctrine\DBAL\Schema\Schema;
use Doctrine\Migrations\AbstractMigration;

final class Version20250501120000 extends AbstractMigration
{
    public function getDescription(): string
    {
        return 'Create application roles without a shared account';
    }

    public function up(Schema $schema): void
    {
        $this->addSql("INSERT INTO role (label) SELECT 'ROLE_ADMIN' WHERE NOT EXISTS (SELECT 1 FROM role WHERE label = 'ROLE_ADMIN')");
        $this->addSql("INSERT INTO role (label) SELECT 'ROLE_TECHNICIAN' WHERE NOT EXISTS (SELECT 1 FROM role WHERE label = 'ROLE_TECHNICIAN')");
    }

    public function down(Schema $schema): void
    {
        $this->addSql("DELETE FROM role WHERE label IN ('ROLE_ADMIN', 'ROLE_TECHNICIAN')");
    }
}
