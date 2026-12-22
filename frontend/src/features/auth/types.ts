export interface LoginCredentials {
    username: string;
    password: string;
}

export interface RegistrationCredentials {
    username: string;
    email: string;
    first_name: string;
    last_name: string;
    password: string;
    password_confirm: string;
}

export interface AuthTokens {
    access: string;
    refresh: string;
}

export interface CurrentUser {
    id: number;
    username: string;
    email: string;
    is_staff: boolean;
}

export interface RegistrationResponse extends AuthTokens {
    user: CurrentUser
}