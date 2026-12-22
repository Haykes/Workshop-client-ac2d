import { Box, Heading, Text } from "@chakra-ui/react";

export function LoginForm() {
    return (
        <Box p={8}>
            <Heading size="lg">Connexion indisponible</Heading>
            <Text>Cette version de l’exercice ne possède pas de service d’authentification.
                La version de la branche principale utilise les comptes créés sur le serveur local.</Text>
        </Box>
    );
}
