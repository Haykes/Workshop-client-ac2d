import { useQuery } from "@tanstack/react-query";

// Cette version de l’exercice ne possède pas de service d’authentification.
export function useSession() {
    return useQuery({
        queryKey: ["session"],
        queryFn: async () => ({ user: null }),
        staleTime: 60_000,
    });
}
