"""Azure client initialization and credential management."""

import os
from azure.identity import AzureCliCredential, ManagedIdentityCredential, ChainedTokenCredential
from azure.storage.blob import BlobServiceClient, ContainerClient
from azure.storage.queue import QueueServiceClient, QueueClient
import structlog

from config import Settings

logger = structlog.get_logger()


def get_azure_credential() -> ChainedTokenCredential | None:
    """
    Get Azure credential with fallback chain.
    
    Credential priority:
    1. User-assigned Managed Identity (via AZURE_CLIENT_ID)
    2. System-assigned Managed Identity
    3. Azure CLI (local development)
    
    Returns:
        ChainedTokenCredential for authentication, or None if using connection string
    """
    # For local development, check for connection string first
    conn_str = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
    if conn_str:
        logger.info("using_connection_string_auth")
        return None  # Signal to use connection string instead
    
    credentials = []
    
    # Check if running with user-assigned managed identity
    client_id = os.environ.get("AZURE_CLIENT_ID")
    if client_id:
        credentials.append(ManagedIdentityCredential(client_id=client_id))
        logger.info("added_user_assigned_managed_identity", client_id=client_id)
    
    # Always try system-assigned managed identity
    credentials.append(ManagedIdentityCredential())
    
    # Fallback to Azure CLI for local development
    credentials.append(AzureCliCredential())
    
    logger.info("credential_chain_configured", num_credentials=len(credentials))
    return ChainedTokenCredential(*credentials)


class AzureClients:
    """Container for Azure service clients."""
    
    def __init__(self, settings: Settings):
        """
        Initialize Azure clients for blob storage and queue.
        
        Args:
            settings: Application settings containing Azure configuration
        """
        self.settings = settings
        self._initialize_clients()
    
    def _initialize_clients(self) -> None:
        """Initialize Azure service clients with appropriate authentication."""
        conn_str = self.settings.azure_storage_connection_string
        
        if conn_str:
            # Use connection string for local development
            self._blob_service_client = BlobServiceClient.from_connection_string(conn_str)
            self._queue_service_client = QueueServiceClient.from_connection_string(conn_str)
            logger.info("initialized_clients_with_connection_string")
        else:
            # Use managed identity or Azure CLI for production
            if not self.settings.azure_storage_account:
                raise ValueError("AZURE_STORAGE_ACCOUNT environment variable is required")
            
            credential = get_azure_credential()
            blob_service_url = f"https://{self.settings.azure_storage_account}.blob.core.windows.net"
            queue_service_url = f"https://{self.settings.azure_storage_account}.queue.core.windows.net"
            
            self._blob_service_client = BlobServiceClient(blob_service_url, credential=credential)
            self._queue_service_client = QueueServiceClient(queue_service_url, credential=credential)
            logger.info(
                "initialized_clients_with_managed_identity",
                storage_account=self.settings.azure_storage_account
            )
        
        # Initialize container and queue clients
        self._raw_container_client = self._blob_service_client.get_container_client(
            self.settings.raw_container
        )
        self._processed_container_client = self._blob_service_client.get_container_client(
            self.settings.processed_container
        )
        self._queue_client = self._queue_service_client.get_queue_client(
            self.settings.azure_queue_name
        )
        
        logger.info(
            "azure_clients_ready",
            queue_name=self.settings.azure_queue_name,
            raw_container=self.settings.raw_container,
            processed_container=self.settings.processed_container
        )
    
    @property
    def blob_service(self) -> BlobServiceClient:
        """Get blob service client."""
        return self._blob_service_client
    
    @property
    def queue_service(self) -> QueueServiceClient:
        """Get queue service client."""
        return self._queue_service_client
    
    @property
    def raw_container(self) -> ContainerClient:
        """Get raw videos container client."""
        return self._raw_container_client
    
    @property
    def processed_container(self) -> ContainerClient:
        """Get processed videos container client."""
        return self._processed_container_client
    
    @property
    def queue(self) -> QueueClient:
        """Get queue client."""
        return self._queue_client
